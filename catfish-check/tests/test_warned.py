"""Tests for the eighteenth round: warnings that name phone numbers, email addresses and bank accounts, and the Excel files they come in."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import dashboard  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
