#!/usr/bin/env python3
"""Asks every source something with a known answer, to see which ones still tell the truth. Sites change their pages without telling anyone.

Usage: selfcheck.py

For a username site that is one well-known account and one name nobody has. It is right when it finds the first with the start date it has always had,
and doesn't find the second. Nothing about your cases is used or sent.
"""

import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import enrich
import money
import onpage
import profiles
import scamlist
import sites
import sources
import traces
import warned

NOBODY = "zqxjkvbcd1"   # short enough for the sites with a limit
# An account that has been there for years, and what must be true of it: the day it was made, the name it shows, or nothing but being there.
KNOWN = {
    "Freelancer": ("alex", "2004-02-24"), "Calendly": ("calendly", ""), "HackerRank": ("shashank21j", "2013-09-13"), "Mixcloud": ("spartacus", "2009-03-10"), "Dailymotion": ("dailymotion", "2007-05-16"), "Wattpad": ("wattpad", "2006-11-05"), "Minds": ("minds", "2012-10-09"),
    "eToro": ("jaynemesis", ""), "Vivino": ("vivino", "Vivino"), "Speedrun": ("cheese", "2015-09-10"), "Trello": ("trello", "2011-09-09"), "Substack": ("platformer", "2021-04-22"), "Hugging Face": ("julien-c", "2019-11-23"), "Twitch": ("shroud", "2012-11-03"),
    "iNaturalist": ("loarie", "2010-10-29"), "Pinterest": ("marthastewart", "Martha Stewart"), "PayPal.Me": ("bob", ""), "Bluesky": ("bsky.app", "2023-04-12"), "Mastodon": ("Gargron", "2016-03-16"), "Keybase": ("max", "2014-02-06"), "Duolingo": ("luis", "2011-11-30"), "X": ("nasa", "2007-12-19"),
    "Steam": ("gabelogannewell", ""), "Chess.com": ("hikaru", "2014-01-06"), "Lichess": ("thibault", "2010-11-22"), "Docker Hub": ("jessfraz", ""), "Hacker News": ("pg", "2006-10-09"), "dev.to": ("ben", "2015-12-27"), "Codeforces": ("tourist", "2010-02-12"), "Gravatar name": ("matt", ""),
    "TikTok": ("tiktok", "2015-02-28"), "YouTube": ("nasa", "2008-06-03"), "SoundCloud": ("diplo", ""), "Linktree": ("linktree", "2021-08-25"), "about.me": ("tony", ""), "Reddit archive": ("spez", ""), "Tinder": ("john", ""), "InterPals": ("alex", ""), "DateInAsia": ("shime", ""), "Threads": ("nasa", "NASA"),
    "Flickr": ("nasacommons", "2009-11-10"), "Letterboxd": ("dave", ""), "Clubhouse": ("paul", ""), "Kick": ("xqc", "2022-10-22"), "Spotify": ("spotify", ""), "GitLab": ("sytses", ""), "Earlier X names": ("libsoftiktok", ""), "Disqus": ("disqus", "2007-10-16"), "Gettr": ("support", "2021-07-01"),
    "WordPress": ("matt", "2005-08-15"), "Imgur": ("sarah", "2010-01-09"), "DeviantArt": ("spyed", "2000-07-15"), "Tumblr": ("staff", "Tumblr Staff"), "osu!": ("peppy", "2007-08-28"), "Untappd": ("greg", ""), "TradingView": ("tradingview", "2011-09-10"), "Farcaster": ("dwr", ""),
    "crates.io": ("dtolnay", "2012-07-09"), "RubyGems": ("tenderlove", ""), "npm": ("sindresorhus", ""),
    "AllMyLinks": ("mark", "2018-05-20"), "Bio Site": ("mark", "MOODSBYMARK"), "Matrix": ("matthew", ""),
    "BandLab": ("meng", "2016-10-06"), "Fansly": ("amouranth", ""), "Audiomack": ("burna-boy", "2019-03-01"), "Myspace": ("tom", "Tom Anderson"), "OpenStreetMap": ("SomeoneElse", "2008-08-24"), "Lemmy": ("ruud", "2023-06-01"), "Fandom": ("Mira84", "2012-09-01"), "Instructables": ("randofo", ""), "Strava": ("kilian", ""),
}


def account_right(name, reader):
    """True, or what is wrong."""
    who, sign = KNOWN[name]
    found = reader(who)
    if not found:
        return "doesn't find an account that is there"
    made = enrich.iso_day(found["created"]) if found.get("created") else ""
    if sign[:1].isdigit() and made != sign:
        return f"gives {made or 'no date'} for an account of {sign}"
    if sign and not sign[:1].isdigit() and sign.lower() not in str(found.get("name")).lower():
        return "shows another name than it should"
    return "finds a name that nobody has" if reader(NOBODY) else True


def all_read(kind, look):
    """Whether every list of a kind could be read. Those that couldn't are named: that isn't a wrong answer, but the others are all there is until they are back."""
    _, read = look(["example.com"])
    missing = sorted({c["name"].split(": ", 1)[1] for c in list(enrich.CHECKS) if c["name"].startswith(kind + ": ") and c["status"] != "ok"})
    if missing:
        raise RuntimeError(f"{read} were read, not {', '.join(missing)}")
    return "all read"


def institution(name):
    """The official site that the register of institutions gives for a name."""
    said = []
    for _, job in traces.institution({"employer": name}, lambda title, status, detail, links=(), **_: said.extend(x["url"] for x in links)):
        job()
    return " ".join(said)


def entry(run, *args):
    """What a check of a wallet, a bank number or a link adds."""
    out = {"facts": [], "signals": [], "links": [], "iban": "", **args[0]}
    run(out, *args[1:])
    return str(out)


def answered(found):
    """For lookups that note a failure themselves: an empty answer after one isn't an answer."""
    last = enrich.CHECKS[-1] if enrich.CHECKS else {}
    if not found and last.get("status") == "error":
        raise RuntimeError(last.get("detail"))
    return str(found)


def others():
    """[(name, question, what the answer must contain)] for the sources that aren't about usernames."""
    year = time.gmtime().tm_year
    return (
        ("Domain registry", lambda: str(enrich.rdap_domain("google.com")), "1997"), ("Domain registry (rdap.org)", lambda: str(enrich.rdap_domain("wikipedia.org")), "2001"), ("Google DNS", lambda: str(enrich.dns("example.com", "NS")), "."),
        ("Cisco OpenDNS filter", lambda: str(sites.filtered("www.internetbadguys.com", *sites.FILTERS[0])), "True"), ("Cloudflare filter", lambda: str(sources.security_dns("malware.testcategory.com")), "True"), ("Norton Safe Web", lambda: str(sites.norton("google.com")), "False"),
        ("Tranco", lambda: entry(lambda r: sites.visits("google.com", r), {}), "Number "), ("EU's licensed crypto firms", lambda: str(sites.licensed().get("bitpanda.com")), "Bitpanda"), ("SEC warning list", lambda: str(len(traces.sec_list()["domains"]) > 1000), "True"),
        ("Addresses on the French list", lambda: str(len(traces.french_mail()) > 200), "True"),
        ("Australia's list of contacts and accounts", lambda: str(len(warned.australia()["emails"]) > 1000), "True"), ("Accounts reported to Taiwan's police", lambda: str(len(warned.reported_accounts()) > 2000), "True"),
        ("Wallets of fake giveaways", lambda: str(warned.giveaway_wallets().get("15xsrjc7slht5zfm6opjsxqtlmk5qrukrc", [0])[0] > 1), "True"), ("Register of institutions", lambda: institution("University of Leeds"), "leeds.ac.uk"),
        ("Official warning lists", lambda: all_read("Official list", traces.official_lists), "all read"), ("Volunteer scam lists", lambda: all_read("Scam list", sources.scam_lists), "all read"),
        ("RoboKiller", lambda: entry(lambda o: sources.robokiller("800", "444", "4444", o), {}), "complaint"), ("Should I Answer", lambda: entry(lambda o: sources.should_i_answer("8004444444", o), {}), "rating"), ("SpamCalls.net", lambda: str(sources.spam_calls("18004444444", {"facts": [], "signals": []}) is None), "True"),
        ("Bank behind an IBAN", lambda: entry(traces.bank, {"iban": "DE89 3704 0044 0532 0130 00"}), "Commerzbank"), ("US routing numbers", lambda: money.us_banks().get("021000021", ""), "CHASE"), ("SWIFT codes", lambda: str(money.swift_banks("DE").get("DEUTDEFF")).upper(), "DEUTSCHE"),
        ("Indian bank codes", lambda: entry(money.ifsc, {"iban": "SBIN0000001"}, ""), "State Bank"), ("Coins on Ethereum", lambda: entry(money.token, {"address": "0x6982508145454Ce325dDbE47a25d4ec3d2311933"}), "PEPE"), ("Coins on Solana", lambda: entry(money.solana_coin, {"address": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"}), "coin"),
        ("Bitcoin Who's Who", lambda: entry(money.bitcoin_reports, {"address": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"}), "reported it"), ("Public holidays", lambda: str(sources.got(f"https://date.nager.at/api/v3/PublicHolidays/{year}/US")), f"{year}-12-25"),
        ("Town coordinates", lambda: str(traces.home_spot("Houston, TX")), "29.7"), ("Ships", lambda: told(lambda item: traces.ships([{"value": "Ever Given", "when": "x"}], item)), "Container"), ("Flights", lambda: told(lambda item: traces.flights([{"value": "BA283", "when": "x"}], item)), "London"),
        ("Texas engineers", lambda: told(lambda item: traces.engineers({"location": "Houston, TX", "occupation": "engineer"}, "John", "Smith", {"engineer"}, item)), "Smith"), ("Address check", lambda: told(lambda item: traces.address({"address": "1600 Pennsylvania Ave NW, Washington, DC 20500"}, item)), "WASHINGTON"),
        ("Scamhaters United", lambda: told(lambda item: traces.scam_haters({}, "Michael", "Fischer", item)), "scamhatersunited"),
        ("Offline list of what scammers used", lambda: str(scamlist.contact("doctormike4556@gmail.com")), "scamhatersunited"), ("Earlier Bluesky names", lambda: str(sources.bluesky_names("did:plc:ragtjsm2j2vknwkz3zp4oxrd")), "paul"),
        ("WhatsApp business names", lambda: answered(traces.whatsapp({}, {"phones": ["+41798931892"]}, "")), "World Health"), ("British number register", lambda: entry(lambda o: sources.uk_block("7400012345", o), {}), "Hutchison"),
        ("Bank codes of 45 countries", lambda: str(len(traces.bank_codes()["where"])) + entry(traces.bank, {"iban": "PL61 1090 1014 0000 0712 1981 2874"}), "Bank"), ("ZIP codes", lambda: str(traces.zip_codes().get("90210")), "Beverly Hills"),
        ("Sucuri SiteCheck", lambda: entry(lambda r: sites.sitecheck("malware.wicar.org", r), {}), "blacklist"), ("DexScreener", lambda: entry(money.market, {"address": "0x6982508145454Ce325dDbE47a25d4ec3d2311933"}), "2023-04-14"),
        ("Who takes complaints at a registrar", lambda: str((enrich.rdap_domain("google.com").get("abuse") or {}).get("email")), "abuse"), ("Posts of a Telegram channel", lambda: entry(lambda r: onpage.channel("telegram", r, {}), {}), "Channel started"),
        ("Words of a page in a web archive", lambda: str(onpage.from_archive("example.com")), "Example Domain"), ("British company by its number", lambda: str(onpage.uk_company("00445790")), "TESCO"),
        ("Earthquakes", quake, "Magnitude 7.1"), ("Arquivo.pt", lambda: str(enrich.look("https://arquivo.pt/wayback/cdx?output=json&limit=1&fl=timestamp&url=houston.com")[1]), "2008"),
        ("Throwaway numbers in use now", lambda: str(len(sources.kept_list("throwaway-now.txt")) > 500), "True"),
        ("New York notaries", lambda: work("John Smith", "Buffalo, NY", "notary"), "Smith"), ("Texas notaries", lambda: work("John Smith", "Houston, TX", "notary"), "Smith"), ("Colorado notaries", lambda: work("John Allen", "Denver, CO", "notary"), "Allen"),
        ("Oregon building trades", lambda: work("John Smith", "Portland, OR", "electrician"), "Smith"), ("Vermont building trades", lambda: work("John Smith", "Burlington, VT", "electrician"), "Smith"),
        ("New York firms by owner", lambda: work("John Smith", "Buffalo, NY", "business owner"), "head of a corporation"), ("Texas firms by owner", lambda: work("John Smith", "Houston, TX", "business owner"), "sales tax"),
        ("New York model agencies", lambda: work("Anna Lee", "New York, NY", "model scout", "Ford Models"), "Ford Models, Inc"),
        ("Bank card numbers", lambda: entry(money.card, {"iban": "", "bin": "45717360"}, ""), "Denmark"),
        ("US charities", lambda: told(lambda item: [j for j in sources.story_jobs({"employer": "American Red Cross", "location": "Houston, TX"}, [], "", "", item) if j[0] == "US charity register"]), "'found'"),
        ("US hospitals", lambda: told(lambda item: [j for j in sources.story_jobs({"employer": "Houston Methodist", "location": "Houston, TX"}, ["medical"], "", "", item) if "health register" in j[0]]), "'found'"),
    )


def work(name, place, job, employer=""):
    first, last = name.split()
    return told(lambda item: [j for j in sources.story_jobs({"name": name, "location": place, "occupation": job, "employer": employer}, [], first, last, item) if j[0] != "Company register"])


def quake():
    """Southern California, July 2019."""
    out = {"signals": [], "rows": []}
    traces.quakes({"location": "Los Angeles, CA"}, [{"at": "2019-07-05T21:00", "utc": "2019-07-06T04:00:00+00:00", "text": "x", "n": 1}], (34.05, -118.24, "Los Angeles"), out)
    return str(out)


def told(make):
    """Everything the story checks say, as text."""
    seen = []
    for _, run in make(lambda *a, **k: seen.append((a, k))):
        run()
    return str(seen)


def ask(job):
    name, run = job
    start = time.time()
    try:
        verdict = run()
    except enrich.Offline:
        return name, "none", "no internet connection", 0
    except Exception as exc:
        return name, "none", f"{exc}"[:220] or type(exc).__name__, time.time() - start
    return name, "right" if verdict is True else "wrong", "" if verdict is True else str(verdict), time.time() - start


def main():
    if enrich.internet_down():
        sys.exit("There is no internet connection, so nothing could be asked.")
    with tempfile.TemporaryDirectory() as tmp:
        enrich.CACHE = os.path.join(tmp, "cache")   # fresh answers only, not the ones kept from earlier
        jobs = [(name, lambda name=name, fn=fn: account_right(name, fn)) for name, fn in (*sources.PROFILES, *profiles.MORE) if name in KNOWN]
        jobs += [(name, lambda q=q, must=must: must in q() or "gives an answer it shouldn't") for name, q, must in others()]
        print(f"Asking {len(jobs)} sources something with a known answer. About a minute.")
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(ask, jobs))
    for kind, mark, title in (("wrong", "✗", "Gives wrong answers now, so don't trust it until it is repaired"), ("none", "!", "Didn't answer. It will show as \"couldn't be checked\", never as \"nothing found\"")):
        rows = [r for r in results if r[1] == kind]
        if rows:
            print(f"\n{title}:")
            for name, _, why, _ in sorted(rows):
                print(f"  {mark} {name}: {why}")
    right = sum(1 for r in results if r[1] == "right")
    print(f"\n✓ {right} of {len(results)} sources answer correctly.")
    return 1 if any(r[1] == "wrong" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
