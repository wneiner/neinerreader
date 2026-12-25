"""Tests for the eighteenth round: warnings that name phone numbers, email addresses and bank accounts, and the Excel files they come in."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import claims  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402
import money  # noqa: E402
import selfcheck  # noqa: E402
import sources  # noqa: E402
import traces  # noqa: E402
import warned  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402

RANKED = {"https://tranco-list.eu/": (200, {"ranks": [{"date": "2026-12-20", "rank": 45_000}]}, {})}


class ExcelTest(unittest.TestCase):
    ROWS = [["帳號", "手法"], ["DE13540300110026124579", "假交友(徵婚詐財)"], ["58620183833", "假投資"]]

    def test_the_old_format(self):
        got = warned.xls_rows(mock_services.old_excel(self.ROWS))
        self.assertEqual(got[:3], self.ROWS)
        self.assertEqual(got[3], ["58620183833", "1234567"])   # numbers that are stored as numbers

    def test_a_text_that_runs_on_in_the_next_record(self):
        whole = mock_services.old_excel(self.ROWS)
        start = 8 + (3 + 4) + (3 + 4) + (3 + 22) + 3   # the first letters of the reason in the second row, two bytes each
        for letters in (1, 4, 8):
            self.assertEqual(warned.xls_rows(mock_services.old_excel(self.ROWS, cut=start + 2 * letters)), warned.xls_rows(whole), letters)

    def test_damaged_files_are_refused(self):
        whole = mock_services.old_excel(self.ROWS)
        for bad in (b"", b"<html>", whole[:600], whole[:1100], whole[:512] + b"\xff" * 2000):
            with self.assertRaises(Exception):
                self.assertTrue(warned.xls_rows(bad))

    def test_the_new_format(self):
        self.assertEqual(warned.xlsx_column(mock_services.new_excel(["Link", "a &amp; b"])), ["Link", "a & b"])


class KeysTest(unittest.TestCase):
    def test_accounts(self):
        for text, key in (("0128-8992-2459-09", "01288992245909"), ("de13 5403 0011 0026 1245 79", "DE13540300110026124579"), ("1234567", ""), ("0000000000", ""), ("BANK OF MONTREAL", ""), (None, "")):
            self.assertEqual(warned.plain_account(text), key, text)

    def test_phones(self):
        for text, key in (("+61 2 8271 8390", "61282718390"), ("(02) 8271 8390", "61282718390"), ("0061 2 8271 8390", "61282718390"), ("+44 (0)20 3961 6436", "442039616436"), ("612 284 2417", ""), ("fax", ""), (None, "")):
            self.assertEqual(warned.phone_key(text), key, text)


class ListsTest(unittest.TestCase):
    def test_accounts_reported_to_the_police(self):
        with mock_net({}):
            got = warned.on_taiwan_list({"ibans": []}, {"accounts": ["7000100200"], "phones": ["7000 101 201", "+1 415 555 0132"]}, [])
        self.assertEqual([(g["value"], "romance scam" in g["text"], "investment scam" in g["text"]) for g in got], [("7000100200", True, False), ("7000 101 201", False, True)])
        self.assertIn("can be a victim too", got[0]["text"])

    def test_nothing_is_fetched_without_a_number(self):
        with mock_net({"list:": RuntimeError("asked")}):
            self.assertEqual(warned.on_taiwan_list({}, {}, []), [])
            self.assertEqual(warned.on_australian_list({}, {}, []), [])

    def test_half_a_list_is_not_kept(self):
        for part in ("9001", "887138826202386432"):
            with mock_net({f"list:detailNo={part}": RuntimeError("down")}):
                self.assertRaises(RuntimeError, warned.reported_accounts)
                self.assertFalse(os.path.exists(os.path.join(enrich.CACHE, "lists", "taiwan-accounts.json")))

    def test_contacts_on_the_australian_list(self):
        case = {"email": "desk@outback-7.example", "phone": "+61255500009"}
        with mock_net({}):
            got = warned.on_australian_list(case, {"emails": ["help@honest-funds-login.example", "real@honestfunds.example"], "accounts": ["445566" + "00012"], "phones": ["+61 2 5552 8888"]}, [{"file": "a.pdf", "phones": ["+61255517777"], "emails": []}])
        by = {g["value"]: g for g in got}
        self.assertEqual(set(by), {"desk@outback-7.example", "+61255500009", "help@honest-funds-login.example", "44556600012", "+61255517777"})   # not the real firm's address, and no number from before 2020
        self.assertIn('posing as the real firm "HONEST FUNDS PTY LTD"', by["+61255517777"]["text"])
        self.assertIn("The bank account 44556600012", by["44556600012"]["text"])
        shown = [f for f in dashboard.cross_checks(case, {"listed": got}, None, None, []) if "(ASIC)" in f["text"]]
        self.assertEqual((len(shown), {f["level"] for f in shown}), (5, {"bad"}))

    def test_an_account_in_a_document(self):
        d = {"file": "invoice.pdf", "signals": [], "facts": []}
        enrich.read_document(d, "INVOICE\nPay to DE89 3704 0044 0532 0130 00 or account number: 7000100200")
        self.assertEqual(d["banks"], ["DE89370400440532013000", "7000100200"])
        with mock_net({}):
            got = warned.on_taiwan_list({}, {}, [d])
        self.assertEqual([(g["value"], g["where"]) for g in got], [("7000100200", "in the document invoice.pdf")])

    def test_their_employer(self):
        def look(name):
            found = []
            with mock_net({}):
                for _, job in warned.fake_firm({"employer": name}, lambda *a, **k: found.append((a, k))):
                    job()
            return found
        self.assertEqual(look("Outback Wealth 12")[0][1]["level"], "warn")
        for fine in ("Zenith", "Honest Funds Pty Ltd", "Shell"):
            self.assertEqual(look(fine), [], fine)
        self.assertEqual(warned.fake_firm({}, None), [])

    def test_a_new_layout_is_not_used(self):
        with mock_net({"list:investor-alert-list.json": [{"a": 1}]}):
            self.assertRaises(RuntimeError, warned.australia)


class SitesTest(unittest.TestCase):
    def test_every_list(self):
        for host, who in (("outback-3.example", "(ASIC)"), ("honest-funds-login.example", "(ASIC)"), ("sfc-warned-3.example", "(SFC)"), ("cyprus-warned-3.example", "(CySEC)"),
                          ("tank-fake-3.example", "Rotterdam"), ("chile-fake-3.example", "(CMF)"), ("chile-two-3.example", "(CMF)"), ("chile-loan-3.example", "(CMF)")):
            with mock_net({}):
                r = enrich.link_checks({"links": [f"https://{host}/x"]})[0]
            self.assertIn(who, text_of(r), host)

    def test_the_real_firms_named_in_a_warning(self):
        with mock_net({}):
            on, read = traces.official_lists(["honestfunds.example", "real-tank-3.example", "shop.example"])
        self.assertEqual((list(on.values()), read), ([[], [], []], len(traces.OFFICIAL)))

    def test_a_known_site_is_only_a_caution(self):
        with mock_net(RANKED):
            r = enrich.link_checks({"links": ["https://cyprus-warned-3.example/x"]})[0]
        self.assertNotIn("bad", levels({"signals": [s for s in r["signals"] if "Cyprus" in s["text"]]}))



class GiveawayTest(unittest.TestCase):
    def look(self, address, chain):
        w = {"address": address, "chain": chain, "signals": []}
        with mock_net({}):
            warned.giveaway(w)
        return [(s["level"], s["text"]) for s in w["signals"]]

    def test_wallets(self):
        self.assertEqual(self.look("0x" + f"{0xabc005:040X}", "Ethereum / EVM")[0][0], "bad")
        self.assertEqual(self.look("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "Bitcoin")[0][0], "warn")   # seen once
        self.assertEqual(self.look("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb", "Bitcoin"), [])   # its checksum is wrong
        level, text = self.look("rpAbLEBbko2XtmyYu4FwXUuAEHRFpfY8gQ", "XRP")[0]
        self.assertEqual((level, "4 fake giveaway sites" in text, "and others" in text, "can have the same address" in text), ("warn", True, True, True))

    def test_it_runs_with_the_other_wallet_checks(self):
        with mock_net({}):
            w = enrich.wallet_checks({"wallets": ["0x" + f"{0xabc005:040x}"]})[0]
        self.assertIn("fake giveaway sites", text_of(w))


class InstitutionTest(unittest.TestCase):
    ANSWER = {"https://api.ror.org/": (200, {"items": [{"organization": {"id": "https://ror.org/1", "status": status, "established": 1871, "domains": ["riverside.example"], "links": [{"type": "website", "value": "https://www.riverside.example"}],
              "names": [{"value": name, "types": ["ror_display", "label"]}, {"value": "RVH", "types": ["acronym"]}], "locations": [{"geonames_details": {"name": "Leeds", "country_name": "United Kingdom"}}]}}
              for name, status in (("Riverside Hospital", "active"), ("Riverside Hospital", "withdrawn"), ("Riverside Hospital of Kent", "active"))]}, {})}

    def look(self, employer, email="", routes=None):
        found = []
        with mock_net(self.ANSWER if routes is None else routes):
            for _, job in traces.institution({"employer": employer, "email": email}, lambda *a, **k: found.append((a, k))):
                job()
        return found

    def test_a_real_one(self):
        (args, more), = self.look("The Riverside Hospital")
        self.assertEqual((args[1], more, args[3]), ("found", {}, [{"label": "Riverside Hospital", "sub": "Leeds, United Kingdom · since 1871", "url": "https://www.riverside.example"}]))
        self.assertIn("doesn't mean they work there", args[2])

    def test_their_email_address(self):
        for mail, level, words in (("a@staff.riverside.example", None, "belongs to it"), ("a@riverside-hospital.example", "warn", "has the name in it"), ("a@gmail.com", None, "It exists"),
                                   ("a@trust.nhs.uk", None, "not at riverside.example"), ("a@riverside.nhs.uk", None, "not at riverside.example"), ("a@riverside.edu", None, "not at riverside.example")):
            (args, more), = self.look("Riverside Hospital", mail)
            self.assertEqual((more.get("level"), words in args[2]), (level, True), mail)

    def test_names_that_are_not_exact(self):
        (args, _), = self.look("Riverside Kent Hospital")
        self.assertEqual((args[1], [x["label"] for x in args[3]]), ("found", ["Riverside Hospital of Kent"]))
        (args, _), = self.look("Northbridge Hospital")
        self.assertEqual(args[1], "not_found")

    def test_it_is_only_asked_about_institutions(self):
        for name in ("Shell Offshore", "Self employed", "", "clinic"):
            self.assertEqual(self.look(name, routes={}), [], name)

    def test_an_answer_that_is_no_answer(self):
        for bad in ((500, None, {}), (200, {"errors": ["x"]}, {})):
            self.assertRaises(RuntimeError, self.look, "Riverside Hospital", "", {"https://api.ror.org/": bad})


class PageTest(unittest.TestCase):
    def test_a_plain_account_number_is_no_iban(self):
        with mock_net({}):
            r = enrich.iban_checks({"ibans": ["7000 100 200"]})[0]
        self.assertEqual((r["iban"], r["cc"], r["what"], r["valid"]), ("7000100200", "", "Account number", False))
        self.assertNotIn("country code", text_of(r))

    def test_a_typed_number_and_one_in_a_chat_are_the_same_account(self):
        chat = {"found": {"accounts": [{"value": "7000100200"}]}}
        a = dashboard.build_index({"id": "a", "ibans": ["7000-100-200"]}, [], None, {"rows": []})
        b = dashboard.build_index({"id": "b"}, [], None, {"rows": []}, None, chat)
        self.assertIn("Same account number, ending in 0200", [m["text"] for m in dashboard.compare_index(a, b)])

    def test_a_bank_code_is_not_an_account(self):
        for raw, kind in (("DEUTDEFF", "swifts"), ("HDFC0001234", "ifscs"), ("061-120-000", "routings"), ("7000100200", "accounts"), ("123456789", "accounts"), ("DE89 3704 0044 0532 0130 00", "ibans")):
            self.assertEqual(money.typed(raw)[0], kind, raw)
            index = [dashboard.build_index({"id": x, "ibans": [raw]}, [], None, {"rows": []}) for x in "ab"]
            self.assertEqual(len(dashboard.compare_index(*index)), int(kind in ("accounts", "ibans")), raw)
        with mock_net({}):
            rows = enrich.iban_checks({"ibans": ["DEUTDEFF", "061120000"]}, {"routings": ["061120000"]})
        self.assertEqual([(r["what"], r["iban"], r["source"]) for r in rows], [("US routing number", "061120000", "you"), ("SWIFT code", "DEUTDEFF", "you")])

    def test_what_speaks_against_their_job(self):
        def work(*items):
            rules = {"independent": dashboard.independent, "rare": dashboard.rare_handle}
            rows = claims.build({"employer": "Riverside Hospital"}, {"story": {"items": list(items)}}, None, None, None, [], {}, [], [], [], rules)
            return " ".join(next(r for r in rows if r["claim"] == "Work")["against"])
        found = {"status": "found", "detail": ""}
        self.assertIn("isn't at the employer's real site", work({**found, "title": "Their employer, register of institutions", "level": "warn", "badge": "Other address"}))
        self.assertIn("a firm of that name", work({**found, "title": "Australian warning list: their employer", "level": "warn"}))
        self.assertEqual(work({**found, "title": "Their employer, register of institutions", "level": "info", "badge": ""}), "")


class SelfCheckTest(unittest.TestCase):
    def test_a_list_that_cannot_be_reached_is_named(self):
        with mock_net({}):
            self.assertEqual(selfcheck.all_read("Official list", traces.official_lists), "all read")
            self.assertEqual(selfcheck.all_read("Scam list", sources.scam_lists), "all read")
        with mock_net({"list:hole.cert.pl": RuntimeError("down")}):
            name, verdict, why, _ = selfcheck.ask(("lists", lambda: selfcheck.all_read("Official list", traces.official_lists)))
        self.assertEqual((verdict, why), ("none", f"{len(traces.OFFICIAL) - 1} were read, not CERT Polska"))


if __name__ == "__main__":
    unittest.main()
