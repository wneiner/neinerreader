"""Tests for the sixth and seventh round: names that are written differently, names that changed, the offline list of what scammers used, and new places to look."""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import aliases  # noqa: E402
import chat  # noqa: E402
import claims  # noqa: E402
import clues  # noqa: E402
import common  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import money  # noqa: E402
import scamlist  # noqa: E402
import sources  # noqa: E402
import traces  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402
from test_joined import RULES, account, build  # noqa: E402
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


class SmallClues(unittest.TestCase):
    """Clues that mean little one by one."""
    HOME = {"name": "Mark Webb", "location": "Houston, TX"}
    MONEY, PAY = {"level": "info", "text": "t", "land": "NG", "via": "naira"}, {"level": "warn", "tag": "place", "text": "t", "land": "NG", "via": "OPay"}

    def look(self, signals=(), phones=(), case=None, **e):
        talk, case = {"signals": list(signals), "found": {"phones": [{"value": p} for p in phones]}}, case or self.HOME
        cross = [c for c in dashboard.cross_checks(case, e, talk, None, []) if "small clue" in c["text"]]
        return cross, claims.build(case, e, talk, None, None, [], {}, [], [], dashboard.collect_places(case, e, None, talk), RULES)

    def test_together(self):
        cross, rows = self.look([self.MONEY, self.PAY], ["+234 803 123 4567"])
        self.assertEqual([c["level"] for c in cross], ["warn"])
        self.assertIn("3 small clues point to Nigeria, not the United States: Amounts in naira in the chat, Number in the chat (+2348031234567), Paying with OPay", cross[0]["text"])
        row = next(r for r in rows if r["claim"] == "Where they live")
        self.assertEqual((row["verdict"], len(row["against"]), row["open"]), ("warn", 1, []))

    def test_not_enough(self):
        self.assertEqual(self.look([self.MONEY, self.PAY])[0], [])
        self.assertEqual(self.look([self.PAY], ["+234 803 123 4567"], ibans=[{"valid": True, "what": "Bank card", "country": "Nigeria", "cc": "NG"}])[0], [])   # the card, the bank and the app are all about where the money goes
        self.assertEqual(self.look([self.MONEY, self.PAY], ["+63 917 123 4567"])[0], [])
        self.assertEqual(self.look([self.MONEY, self.PAY], ["+234 803 123 4567"], case={"name": "Ade", "location": "Lagos, Nigeria"})[0], [])
        self.assertEqual(self.look([self.MONEY, self.PAY], ["+234 803 123 4567"], case={"name": "Ade"})[0], [])

    def test_who_says_where_they_are_from_hides_nothing(self):
        rows = [("Anna", "Hi"), ("Kwame", "I grew up in Accra and moved here in 2015"), ("Kwame", "My sister pays 2000 cedis a month for rent"), ("Anna", "wow"), ("Kwame", "cheap, 1500 cedis is normal. She uses my Telecel Cash account"), ("Kwame", "call her on +233 24 123 4567")]
        case = dict(self.HOME, name="Kwame Mensah", chat_them="Kwame")
        out, _ = chat.analyse([{"at": datetime(2026, 12, 1, 10, i), "sender": s, "text": t} for i, (s, t) in enumerate(rows)], case)
        self.assertEqual(out["lands"], ["GH"])
        self.assertEqual([c for c in dashboard.cross_checks(case, {}, out, None, []) if "small clue" in c["text"]], [])

    def test_from_the_chat_itself(self):
        rows = [("Anna", "Hi"), ("Mark", "I need just 50,000 naira for the hospital"), ("Anna", "what?"), ("Mark", "that is not much, 20000 naira is for the drugs"), ("Mark", "please send it to my opay account, call +234 803 123 4567")]
        out, _ = chat.analyse([{"at": datetime(2026, 12, 1, 10, i), "sender": s, "text": t} for i, (s, t) in enumerate(rows)], dict(self.HOME, chat_name="Mark"))
        self.assertEqual({p["kind"] for p in dashboard.collect_places(self.HOME, {}, None, out)}, {"money", "account", "number"})


class SomebodyElse(unittest.TestCase):
    """Things that look like another name and aren't."""

    def called(self, *texts, claimed="Mark Webb"):
        names = aliases.self_names(said(*texts), lambda m: "")
        return names, aliases.compare_said(names, claimed)

    def test_another_person_with_the_phone(self):
        names, signals = self.called("Hi this is Emma. Mark is sleeping")
        self.assertEqual([s["level"] for s in signals], ["info"])
        self.assertEqual(dashboard.collect_names({"name": "Mark Webb"}, {}, None, {"called": names}), [])
        self.assertEqual([s["level"] for s in self.called("Hi this is Emma.")[1]], ["warn"])

    def test_names_from_everywhere(self):
        for text, name in (("My name is Nguyễn Văn An", "Nguyễn Văn An"), ("My name is Søren Kjær and I sail", "Søren Kjær"), ("my name is ana sofia", "Ana Sofia"), ("My name's Jean-Pierre de la Cruz.", "Jean-Pierre de la Cruz"), ("My name is Peter Thanks for adding me", "Peter")):
            self.assertEqual([n["name"] for n in self.called(text)[0]], [name], text)

    def test_no_names(self):
        for text in ("I'm Gay. Hope that's fine", "My name is Inigo Montoya. You killed my father", "I'm Buddhist.", "my name is Slim Shady"):
            self.assertEqual(self.called(text), ([], []), text)

    def test_first_names_that_look_like_small_words(self):
        for a, b in (("Al Green", "Al Brown"), ("Van Nguyen", "Van Tran"), ("Le Tran", "Le Pham"), ("Von Miller", "Von Smith")):
            self.assertEqual(common.name_relation(a, b), (False, "surname"), a)
        for a, b in (("Le Nguyen", "Tran Nguyen"), ("Carlos de la Rosa", "Miguel de la Vega"), ("Peter van der Berg", "Jan van der Meer"), ("Ahmed Al Sayed", "Omar Al Sayed")):
            self.assertIsNot(common.name_relation(a, b)[0], True, a)

    def test_one_idea_is_one_source(self):
        case = {"name": "Mark Webb", "email": "harley.davidson88@mail.example", "usernames": ["harley_davidson88"]}
        self.assertEqual([c["text"] for c in dashboard.cross_checks(case, {}, None, None, []) if c.get("tag") == "name"], [])
        one = dashboard.cross_checks(case, {"profiles": [account("X", "harley_davidson88", name="Harley Davidson")]}, None, None, [])
        self.assertFalse(any("separate sources" in c["text"] for c in one))
        kowalski = {"email": {"names": [{"source": "Gravatar", "name": "Anna Kowalski"}]}}
        two = dashboard.cross_checks({"name": "Anna Berg", "email": "anna.kowalski@mail.example", "usernames": ["anna_kowalski"]}, kowalski, None, None, [])
        self.assertTrue(any(c["level"] == "warn" and c["text"].startswith("2 separate sources") for c in two))

    def test_short_names_of_honest_people(self):
        for a, b in (("Yejin", "Ye-jin Park"), ("Minjun", "Kim Min-jun"), ("Femi", "Oluwafemi Ade"), ("JP", "Jean-Pierre Dupont"), ("AJ", "Andrew James Miller"), ("Raj Kumar", "Rajkumar Singh"), ("Kevin Li", "Li Xiaoming"), ("Gianni", "Giovanni Rossi"), ("Mia", "Maria Webb")):
            self.assertIsNot(common.name_relation(a, b)[0], False, (a, b))
        self.assertIs(common.name_relation("Kevin", "Mark Webb")[0], False)

    def test_more_ways_to_give_a_name(self):
        for text, name in (("I'm Dr. Kevin Brown.", "Kevin Brown"), ("My name is Sgt. Kevin Brown", "Kevin Brown"), ("My name is Frank Miller", "Frank Miller"), ("My name is Grace Johnson", "Grace Johnson"), ("The name is Kevin", "Kevin"), ("I go by Kevin", "Kevin"), ("It's Kevin from Tinder", "Kevin"), ("Kevin here", "Kevin"),
                           ("Hi, I'm Kevin and I live in Ohio", "Kevin"), ("I'm Kevin 😊", "Kevin"), ("Love, Kevin", "Kevin")):
            self.assertEqual([n["name"] for n in self.called(text)[0]], [name], text)
        for text in ("At Starbucks my name is Bob", "He goes I'm Steve.", "I'm Homer Simpson."):
            self.assertEqual(self.called(text)[1], [], text)

    def test_what_programs_put_around_a_sender(self):
        for shown, name in (("Mark via LinkedIn", "Mark"), ("Mark's iPhone", "Mark"), ("Mark (work)", "Mark"), ("No Reply", ""), ("Outlook User", ""), ("Mark Webb via DocuSign", "Mark Webb"), ("Mark Webb", "Mark Webb")):
            self.assertEqual(aliases.sender(shown), name)

    def test_nothing_to_compare_with(self):
        e = {"headers": {"name": "Kevin Brown"}, "whatsapp": [{"number": "+1", "name": "Kevin Brown", "main": True, "official": False}]}
        self.assertEqual([c["level"] for c in dashboard.cross_checks({}, e, None, None, []) if c["tag"] == "name"], ["info"])

    def test_small_changes_of_a_shown_name(self):
        for a, b in (("Mark | she/her", "Mark"), ("Mark Webb", "Webbie"), ("Mark Webb", "Spooky Mark"), ("Anna Kowalski", "Anna Berg"), ("Mark Webb", "Mark Webb (on holiday)"), ("Mark Webb", "Happy New Year"), ("Mark Webb", "On vacation"), ("Mark Webb", "Merry Christmas")):
            self.assertFalse(aliases.another(a, b), (a, b))
        self.assertTrue(aliases.another("Mark Webb", "David Cole"))
        self.assertEqual(aliases.renamed("Bluesky", "markwebb.dev", [("www.markwebb.com", ""), ("markwebb.com", ""), ("markw", "")], "")[0], "info")
        old = {"generated": "2026-12-01", "profiles": [account("Tinder", name="Mark"), account("Steam", name="Mark")]}
        new = {"profiles": [], "checks": [{"name": "Tinder @mark_w88", "status": "ok"}, {"name": "Steam @mark_w88", "status": "ok"}]}
        self.assertEqual({x["platform"]: x["level"] for x in aliases.changes(old, new, "2026-12-23")}, {"Tinder": "info", "Steam": "warn"})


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
        self.assertTrue(all(p[1].startswith("https://www.scamhatersunited.com/") for p in posts if p[1] != scamlist.CLAIR))
        self.assertEqual(scamlist.contact("doctormike4556@gmail.com")["posts"], 9)
        for nobody in ("me@x.example", "+1 415 555 0132", "+44 20 7946 0123", "1-877-382-4357", "202-324-3000", "+1 519 661 5670"):   # the last three are the FTC, the FBI and a police force, which the posts tell people to call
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


class OnePost(unittest.TestCase):
    """Different things that lead to the same post belong together."""
    POST, LIST = "https://www.scamhatersunited.com/2020/05/michael-stewart-attorney.html", "https://www.scamhatersunited.com/2020/03/doctors-fake-emails-and-telephone.html"

    def cross(self, name, *urls, letter=""):
        images = [{"file": "a.jpg", "origin": "provided", "listed": urls[0]}]
        e = {"story": {"items": [{"title": "Scamhaters United: their email address", "status": "found", "level": "bad", "results": [{"url": u} for u in urls[1:2]]}, {"title": "Scamhaters United: their name", "status": "found", "level": "info", "results": [{"url": urls[0]}]}]}}
        chat = {"signals": [{"level": "bad", "tag": "script", "text": "x", "url": letter}]} if letter else None
        return [c["text"] for c in dashboard.cross_checks({"name": name}, e, chat, None, images) if c["tag"] == "reports"]

    def test_together(self):
        self.assertEqual(self.cross("Mark Webb", self.POST, self.POST), ["One and the same post about a scammer has the photo a.jpg and their email address in it"])
        self.assertEqual(self.cross("Mark Webb", self.POST, self.LIST), [])
        self.assertEqual(len(self.cross("Mark Webb", self.POST, self.LIST, letter=self.LIST)), 1)
        self.assertIn("about the name they gave you, Michael Stewart", self.cross("Michael Stewart", self.POST, self.LIST)[0])
        self.assertEqual(self.cross("Mike Stewart", self.POST, self.LIST), [])
        self.assertEqual(self.cross("Mark Webb", self.POST, self.LIST, letter=scamlist.CLAIR), [])

    def test_between_cases(self):
        index = lambda i, *urls: dashboard.build_index({"id": i}, [{"file": "a.jpg", "sha256": i, "listed": u} for u in urls], None, {"rows": []})   # noqa: E731
        texts = lambda a, b: [m["text"] for m in dashboard.compare_index(a, b)]   # noqa: E731
        self.assertEqual(len(texts(index("a", self.POST), index("b", self.POST))), 1)
        self.assertGreater(scamlist.crowds()[self.LIST], 25)
        self.assertEqual(texts(index("a", self.LIST), index("b", self.LIST)), [])   # a long list of addresses ties nobody to anybody
        card = lambda i: dashboard.build_index({"id": i}, [], None, {"rows": []}, None, {"cards": [{"value": "4539 14** **** 6467"}]})   # noqa: E731
        self.assertEqual([m["strength"] for m in dashboard.compare_index(card("a"), card("b"))], ["strong"])

    def test_whose_page_it_is(self):
        e = {"known": [{"value": "https://facebook.com/a.real.man", "kind": "account", "url": self.POST, "level": "warn", "text": "t", "where": "a link they sent"}]}
        cross = lambda images, **more: [(c["level"], c["text"]) for c in dashboard.cross_checks({"name": "Mark Webb"}, dict(e, **more), None, None, images) if "One and the same" in c["text"]]   # noqa: E731
        self.assertEqual(cross([]), [])
        level, text = cross([{"file": "a.jpg", "origin": "provided", "listed": self.POST}])[0]
        self.assertEqual((level, "photos were stolen" in text), ("warn", True))   # his photo and his real page are in the post because somebody else used them

    def test_verses_and_poems(self):
        for text in ("And if I go and prepare a place for you, I will come again, and receive you unto myself; that where I am, there ye may be also.", "These things I have spoken unto you, that in me ye might have peace. In the world ye shall have tribulation: but be of good cheer; I have overcome the world.",
                     "Shall I compare thee to a summer's day? Thou art more lovely and more temperate: Rough winds do shake the darling buds of May, and summer's lease hath all too short a date",
                     "I take you to be my wedded wife, to have and to hold from this day forward, for better, for worse, for richer, for poorer, in sickness and in health, to love and to cherish, till death us do part"):
            self.assertIsNone(scamlist.script(clues.quote_words(text)), text)

    def test_older_letters(self):
        self.assertGreater(scamlist.crowds()[scamlist.CLAIR], 50_000)
        with mock.patch.object(scamlist, "script", return_value=(0, 20, {"posts": 1, "day": "before-2008", "url": scamlist.CLAIR})):
            self.assertIn("before 2008", clues.scripts(said("x"))[0]["text"])

    def test_mail_providers(self):
        for address, country in (("a@mail.ru", "RU"), ("a@rediffmail.com", "IN"), ("a@yahoo.com.ph", "PH"), ("a@hotmail.co.uk", "GB"), ("a@yahoo.fr", "FR"), ("a@comcast.net", "US"), ("a@gmail.com", ""), ("a@yahoo.com", ""), ("a@outlook.com", ""), ("a@live.com", ""), ("", ""), ("a@yahoo.co", "")):
            self.assertEqual(common.mail_country(address), country, address)
        row = build({"location": "Houston, TX", "email": "mark@mail.ru"})["Where they live"]
        self.assertEqual((row["verdict"], row["open"]), ("none", ["Russia: Their email provider (mail.ru). Weak on its own"]))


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

    def test_the_turkish_list_is_only_a_caution(self):
        with mock_net({"list:USOM-Blocklists": "\n".join(f"turkish-{i}.example" for i in range(200)), "list:ChongLuaDao": "\n".join(f"viet-{i}.example" for i in range(200)), "https://tranco-list.eu/": page({"ranks": []})}):
            on, _ = traces.official_lists(["turkish-7.example"])
            volunteers, _ = sources.scam_lists(["viet-7.example"])
        self.assertEqual((on["turkish-7.example"], volunteers["viet-7.example"]), (["Turkey's cyber security agency"], ["Chống Lừa Đảo, Vietnam's anti-scam project"]))
        with mock_net({"list:USOM-Blocklists": "\n".join(f"turkish-{i}.example" for i in range(200)), "https://tranco-list.eu/": page({"ranks": []})}):
            r = enrich.link_checks({"links": ["https://turkish-7.example/x"]})[0]
        self.assertEqual([s["level"] for s in r["signals"] if "Turkey" in s["text"]], ["warn"])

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

    def test_talk_about_services_is_no_request(self):
        for text in ("I send my mom money by GCash every month, she is in Manila", "My grandma in Manila loves it when I send her GCash", "I worked at Sberbank before I emigrated in 2009", "There's an OXXO on every corner in Cancun, loved my vacation", "My brother Bhim lives in Dallas",
                     "Never pay strangers with OPay or gift cards", "My email is john@apl.jhu.edu", "my address is mark@upi.com", "Did you watch the documentary on M-Pesa? fascinating", "my friend sends money home by bkash", "I'm a software engineer, we integrated Paytm and PhonePe at my last job"):
            self.assertEqual(clues.local_services(said(text), "US"), [], text)
        for text, home in (("I pay with M-Pesa", "MZ"), ("send it by vodafone cash", "EG"), ("my Ziraat bank account in Frankfurt", "DE"), ("send it to my gtbank account", "GB"), ("send it by orange money", "BW"), ("use mtn momo", "NG")):
            self.assertEqual(clues.local_services(said(text), home), [], text)
        for text in ("please send the money through gcash to 09171234567", "You can pay into my agent's GTBank account", "I use opay", "I have a kuda account, send it there", "Opay 8012345678 Blessing Ade", "Can you do gcash?"):
            self.assertEqual(len(clues.local_services(said(text), "US")), 1, text)

    def test_nothing_to_steal_in_the_results(self):
        def run(text):
            at = datetime(2026, 12, 1, 10)
            rows = [("Anna", "Hi"), ("Mark", "Hello dear"), ("Anna", "How are you?"), ("Mark", text), ("Anna", "wow ok"), ("Mark", "I am fine")]
            out, _ = chat.analyse([{"at": at + timedelta(minutes=7 * i), "sender": s, "text": t} for i, (s, t) in enumerate(rows)], {"name": "Mark Webb", "location": "Houston, TX", "chat_name": "Mark"})
            return out, json.dumps(out)
        for card in ("4539 1488 0343 0007", "4539148803430007", "4539-1488-0343-0007", "4539.1488.0343.0007", "4539\u00a01488\u00a00343\u00a00007"):
            for rest in ("", " 04/29 cvv 321", " exp 0429 321", ", expires 04/2029, security code 321"):
                out, text = run(f"use my card to pay the customs fee today my love {card}{rest} and tell nobody about it please")
                self.assertEqual([c["value"] for c in out["cards"]], ["4539 14** **** 0007"], card + rest)
                self.assertNotRegex(text, r"0343|\b321\b", card + rest)
                self.assertNotIn("phones", out["found"])
        self.assertNotIn("hunter2", run("log in to my bank account, the username is mark88 and the password is hunter2SECRET, please check my balance my love")[1])
        for same in ("DE89 3704 0044 0532 0130 00 is my iban", "call me on +1 415 555 0132", "your password is wrong", "https://x.com/a/status/4539148803430007", "the parcel 4539148803430007 is on its way", "I paid 4000 1234 5678 9010 of them"):
            self.assertEqual(clues.hide(same), same)

    def test_other_secrets(self):
        for text, left in (("My social security number is 123 45 6789 my love", "123 45"), ("send it to my amex card 3714 4963 5398 431", "4963"), ("4539 1488 0343 6467 Mark Webb 04/28 731", "731"), ("user Mark55 and password Hunter2! so you can see", "Hunter2"), ("4539148803436467 5500005555555559", "0055"),
                           ("card=4539148803436467", "0343"), ("the pin for the card is 4821", "4821"), ("4539_1488_0343_6467", "0343"), ("the 3 digits on the back 731", "731"), ("password for my bank is Hunter2!", "Hunter2"), ("contraseña: Sol2024", "Sol2024"), ("４５３９ １４８８ ０３４３ ６４６７", "０３４３")):
            self.assertNotIn(left, clues.hide(text), text)

    def test_links_stay_whole(self):
        for link in ("https://icloud-password-reset1.com/verify", "https://t.me/pw-gold24signals", "https://account-password-verify.com/login?id=55", "https://trade-gold24.com/login"):
            for text in (f"open {link} now", f"password: {link}", f"the password is on {link}"):
                self.assertIn(link, clues.hide(text), text)
        self.assertEqual(clues.hide("https://x.example/login?user=mark&password=Test1234&ref=77"), "https://x.example/login?user=mark&password=•••&ref=77")
        for same in ("Forgot the password - mark.webb77@gmail.com is my mail", "What is your password? - +14155550132 is mine", "my pin code is 560001", "the password is wrong", "I passed the test 2024", "REACH ME ON 00221-515-1432"):
            self.assertEqual(clues.hide(same), same)

    def test_a_card_in_a_message_of_its_own(self):
        self.assertEqual([c["value"] for c in clues.cards(said("Here is my card number, please load $200", "4539 1488 0343 6467"), lambda m: "")], ["4539 14** **** 6467"])

    def test_excuses_dont_hide_a_request(self):
        level = lambda text: next((s["level"] for s in clues.local_services(said(text), "US")), "")   # noqa: E731
        for text in ("If your bank don't work, send to my opay account", "I was robbed, please send 200 to my gcash number 09171234567", "Zelle don't work here, use my opay account instead", "Pls gcash 500", "gcash me 50 dollars please", "I will send you my opay account", "Western union refused, use MTN mobile money"):
            self.assertEqual(level(text), "warn", text)
        for text in ("I use GCash when I visit my family in Cebu", "I have a Paytm account from my time in Bangalore", "My Capitec account is still open"):
            self.assertEqual(level(text), "info", text)
        for text in ("My cousin in Manila got a new GCash account and loves it", "Do you use GCash?", "You can use GCash in the Philippines now", "I still have my Capitec card lol", "I also have an Oxxo near my house in Tijuana", "In Thailand you just pay with promptpay, it's great"):
            self.assertEqual(level(text), "", text)

    def test_letters_reach_the_report(self):
        rows = [("Anna", "Hi"), ("Mark", "Hello dear"), ("Anna", "How are you?"), ("Mark", "Though you may wonder why I am so soon revealing myself to you without knowing you, well, I will say that my mind convinced me that you are the true person"), ("Anna", "ok")]
        out, _ = chat.analyse([{"at": datetime(2026, 12, 1, 10, i), "sender": s, "text": t} for i, (s, t) in enumerate(rows)], {"name": "Mark Webb", "chat_name": "Mark"})
        self.assertEqual([s["level"] for s in out["signals"] if "a scammer sent to somebody else" in s["text"]], ["bad"])

    def test_shops_are_no_people(self):
        for shop in ("Lily Boutique", "Victoria Flowers", "Austin Plumbing", "Jordan Bakery", "Sofia Events", "Madison Rentals", "Denver Roofing", "Paris Nails", "Mercedes Benz", "Charlotte Taxi", "Google Calendar", "Riverside Dental", "Booking Confirmation", "Dad", "Cole Family", "The Coles"):
            self.assertTrue(aliases.no_person(shop) or not aliases.person(shop), shop)
        for name in ("Kevin Wood", "Linda Church", "Kevin Barber", "Kevin Cross", "Courtney Love", "Mark Webb", "Tom Baker", "Sam Hill", "Austin Miller", "Grace King", "Anna K.", "Dr Mark Webb"):
            self.assertEqual((aliases.no_person(name), aliases.person(name)), (False, "sure"), name)
        for name in ("Chukwudi Okafor", "Olena Petrenko", "Nguyễn Văn An"):   # not on the American lists, and still people
            self.assertFalse(aliases.no_person(name), name)
        w = lambda n: {"whatsapp": [{"number": "+1", "name": n, "main": True, "official": False}]}   # noqa: E731
        self.assertEqual([dashboard.whatsapp_flag(w(n), "Ana Cruz")[0]["level"] for n in ("Lily Boutique", "Mark Webb", "Mark", "Ana")], ["info", "warn", "info", "info"])

    def test_one_thing_once(self):
        wrote = {"emails": ["doctormike4556@gmail.com", "Doctor.Mike4556@gmail.com", "doctormike4556+a@googlemail.com"], "phones": ["(310) 945-2329", "310-945-2329", "+1 310 945 2329"], "links": ["http://facebook.com/odenusi.taiye.5", "https://m.facebook.com/OdenusiTaiye5?ref=x"]}
        got = traces.on_scam_list({"name": "Mark Webb"}, wrote, [{"file": "a.pdf", "emails": ["doctormike4556@gmail.com"]}], "doctormike4556@gmail.com")
        self.assertEqual([x["level"] for x in got], ["warn", "bad", "bad"])
        self.assertIn("asks replies to and in the chat", got[1]["text"])
        self.assertEqual(traces.on_scam_list({"email": "doctor.mike4556@gmail.com", "phone": "+13109452329"}, dict(wrote, links=[]), []), [])   # asked about by itself already

    def test_a_charity_with_a_longer_name(self):
        case = {"name": "Mark Webb", "location": "Houston, TX", "occupation": "volunteer", "employer": "American Red Cross"}
        def look(*names, **more):
            with mock_net({"https://projects.propublica.org/": page({"organizations": [{"name": n, "ein": 1} for n in names]})}):
                return [i for i in enrich.story_checks(dict(case, **more))["items"] if "charity" in i["title"]]
        self.assertEqual([(i["status"], "official names" in i["detail"]) for i in look("American National Red Cross")], [("found", True)])
        both = look("American Red Cross Overseas Association", "American National Red Cross")
        self.assertIn("2 with longer names", both[0]["detail"])
        self.assertIn("1 American charity with this name", look("American Red Cross", "American National Red Cross")[0]["detail"])
        self.assertEqual([i["status"] for i in look("Red Rock Ranch")], ["not_found"])
        self.assertEqual(look(occupation="on a mission, rig engineer", employer="Mission Foods"), [])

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
