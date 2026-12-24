#!/usr/bin/env python3
"""Build a made-up example so you can see what the dashboards look like.

Usage: demo.py FOLDER

Three invented cases go through the real analysis code. The online services are replaced by canned answers
(tests/mock_services.py), so nothing is looked up, nothing is sent and no real person is involved.
"""

import csv
import hashlib
import json
import os
import random
import shutil
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tests"))

import chat  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402
from common import sha256  # noqa: E402

NOW = datetime.now().replace(minute=0, second=0, microsecond=0)
START = NOW - timedelta(days=20)
ART = os.path.join(HERE, "demo")

# (day, their-clock hour, who, text). "Mark" writes in the daytime of a clock 7 hours ahead of Houston.
STORY = [
    (0, 9, "M", "Good morning beautiful, your smile stopped me from scrolling. I'm Mark, petroleum engineer from Houston"),
    (0, 15, "J", "Ha, thank you! I'm Jamie. An engineer, that sounds interesting"),
    (0, 16, "M", "I am on an oil rig in the Gulf right now, my contract ends in six weeks and then I come home for good"),
    (1, 8, "M", "Good morning my queen, I never felt this way about anyone before in my whole life and I thank God every day"),
    (1, 16, "J", "That's sweet, but we only started talking yesterday :)"),
    (1, 17, "M", "When you know, you know. I love you already and I want to marry you one day"),
    (2, 12, "M", "I am 45 years old, a widower, and my daughter is my whole world"),
    (3, 10, "M", "This app is not good on the rig. Text me on WhatsApp so we can talk properly"),
    (3, 15, "M", "It's 3 pm here and we are still working on the deck of the MV Nordic Crown"),
    (4, 16, "J", "Could we do a quick video call tonight?"),
    (4, 17, "M", "My camera is broken on the rig and the network here is very bad, we are not allowed video calls for security reasons"),
    (5, 20, "M", "It's snowing here today, very cold on the rig"),
    (6, 9, "M", "Please don't tell your family about us yet, people get jealous and I want to surprise them"),
    (7, 11, "M", "I love you not because of who you are, but because of who I am when I am with you"),
    (7, 14, "M", "I sent you a parcel with a gift, the tracking number is 1Z999AA10123456785. My flight home is BA 283"),
    (8, 11, "M", "My dear I have an emergency, the customs office is holding my equipment and I need to pay a clearance fee"),
    (8, 12, "M", "PTT-0001.opus (file attached)"),
    (8, 16, "J", "Oh no. Can't your company sort that out?"),
    (8, 17, "M", "My bank account is frozen while I am offshore. I need you to send $2,000 by gift cards today, I will pay you back double when I land"),
    (9, 10, "M", "Good morning Susan, I dreamed of you all night"),
    (9, 11, "J", "Who is Susan?"),
    (9, 16, "J", "I'm not comfortable with that"),
    (9, 17, "M", "I thought you loved me. If you trusted me you would help"),
    (10, 12, "M", "You can also send it to the account of my friend. Green Dot Bank, routing number 061120000, account name: Gloria Hensley"),
    (10, 20, "M", "Though you may wonder why I am so soon revealing myself to you without knowing you, well, I will say that my mind convinced me that you are the true person"),
    (11, 13, "M", "I'm 52, I don't have children, only you matter to me"),
    (12, 10, "M", "My mentor showed me a trading platform with guaranteed profit, you should invest too: https://bit.ly/3xyz"),
    (13, 9, "M", "You are all I think about out here on the water. Yours always, David"),
    (13, 11, "M", "Just send the first deposit in USDT to this wallet address TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE and I will guide you"),
    (15, 9, "M", "You will get a text now, send me the 6 digit code so I can verify your account"),
]
SMALL_TALK = ["How is your day going?", "I just finished my shift", "Did you eat well today?", "Thinking of you", "The sea is rough this morning",
              "What are you cooking tonight?", "I had coffee and thought of you", "Tell me about your weekend", "The crew says hello", "It is very windy here"]
REPLIES = ["Good, just busy with work", "Pasta tonight!", "Ha, say hi back", "Long day, talk later", "Going for a run soon"]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def put_json(path, data):
    write(path, json.dumps(data, indent=1, ensure_ascii=False))


def sherlock(case_dir, handle, sites):
    path = os.path.join(case_dir, "results", "sherlock", handle + ".csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow("username,name,url_main,url_user,exists,http_status,response_time_s".split(","))
        for name, url in sites.items():
            w.writerow([handle, name, url, url.replace("{}", handle), "Claimed", 200, 0.4])
        for i in range(120):    # sites that answered "no such user", and a few that blocked the check
            w.writerow([handle, f"Site {i}", "", "", "Unknown" if i % 9 == 0 else "Available", 404, 0.3])


def run_log(case_dir, tools):
    lines = [json.dumps({"tool": t, "status": "ok", "seconds": s, "detail": d, "at": NOW.astimezone().isoformat()}) for t, s, d in tools]
    write(os.path.join(case_dir, "results", "runlog.jsonl"), "\n".join(lines) + "\n")


def new_case(home, slug, photos, **fields):
    case_dir = os.path.join(home, slug)
    os.makedirs(os.path.join(case_dir, "images"))
    for p in photos:
        shutil.copy(os.path.join(ART, p), os.path.join(case_dir, "images", p))
    stamp = NOW.astimezone().isoformat()
    case = {"id": slug, "demo": True, "email": "", "phone": "", "variants": [], "links": [], "wallets": [], "ibans": [], "image_urls": [],
            "created": stamp, "updated": stamp}
    case.update(fields)
    put_json(os.path.join(case_dir, "case.json"), case)
    return case_dir


def conversation():
    """The story above plus ordinary small talk, stamped in Houston time as Jamie's phone would export it."""
    rng = random.Random(7)
    rows = list(STORY)
    for day in range(17):
        for hour in rng.sample(range(8, 23), 5):
            rows.append((day, hour, "M", rng.choice(SMALL_TALK)))
        rows.append((day, 23, "J", rng.choice(REPLIES)))
    out = []
    for day, hour, who, text in rows:
        at = START.replace(hour=0) + timedelta(days=day, hours=hour - 7, minutes=rng.randrange(60))
        out.append((at, "Mark Williams" if who == "M" else "Jamie", text))
    return "\n".join(f"{at:%Y-%m-%d %H:%M} {name}: {text}" for at, name, text in sorted(out))


def build_mark(home):
    d = new_case(home, "example-mark", ["mark_rig.jpg", "mark_beach.jpg", "mark_office.png"], title="Mark from Hinge", name="Mark Williams",
                 location="Houston, TX", platform="Hinge", usernames=["mark.w.drilling", "markw_rig99"], email="mark@rigmail-services.com",
                 phone="+1 415 555 0132", occupation="Petroleum engineer on an oil rig", employer="Gulf Deepwater Services",
                 their_timezone="America/Chicago", my_timezone="America/Chicago", links=["grabify.link/ABC123"],
                 mrz="P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<|L898902C36UTO7408122F1204159ZE184226B<<<<<10")
    r = os.path.join(d, "results")
    write(os.path.join(d, "input", "chat.txt"), conversation())
    put_json(os.path.join(r, "voices.json"), {"files": {"PTT-0001.opus": {"sha256": hashlib.sha256(b"made up").hexdigest(), "bytes": 9000, "language": "en", "seconds": 11.4,
             "text": "My love, the captain says they only let my tools go when the customs fee is paid. Please can you send me the money this week? I will pay you back."}}, "found": 1, "model": "small", "installed": True})
    sent = NOW - timedelta(days=9)
    utc = sent.replace(hour=16)
    write(os.path.join(d, "input", "headers.eml"),
          f"Received: from mx.google.com (mx.google.com [10.0.0.1]) by me; {utc:%a, %d %b %Y} 10:00:00 -0600\n"
          f"Received: from [192.168.1.5] (unknown [1.2.3.4]) by smtp.rigmail-services.com; {utc:%a, %d %b %Y} 17:00:00 +0100\n"
          "Authentication-Results: mx.google.com; spf=fail smtp.mailfrom=other.example\nFrom: Mark Williams <mark@rigmail-services.com>\n"
          f"Reply-To: p.lindqvist.private@gmail.com\nDate: {utc:%a, %d %b %Y} 17:00:00 +0100\nSubject: my love\n\nbody\n")
    write(os.path.join(d, "documents", "bank_letter.pdf"),
          "%PDF-1.4\n1 0 obj << /Producer (iLovePDF) /Creator (Adobe Photoshop 24.1) /Author (Peter Lindqvist) "
          f"/CreationDate (D:{sent - timedelta(days=14):%Y%m%d}101500) /ModDate (D:{sent:%Y%m%d}090000) >> endobj\n%%EOF")
    sherlock(d, "mark.w.drilling", {"Instagram": "https://www.instagram.com/{}", "Reddit": "https://www.reddit.com/user/{}"})
    sherlock(d, "markw_rig99", {"Instagram": "https://www.instagram.com/{}", "Reddit": "https://www.reddit.com/user/{}", "GitHub": "https://github.com/{}",
                                "Telegram": "https://t.me/{}"})
    put_json(os.path.join(r, "maigret", "report_markw_rig99_simple.json"), {
        "Instagram": {"username": "markw_rig99", "url_user": "https://www.instagram.com/markw_rig99", "status": {"status": "Claimed", "tags": ["photo"]}},
        "Cash App": {"username": "markw_rig99", "url_user": "https://cash.app/$markw_rig99", "status": {"status": "Claimed", "tags": ["finance"]}}})
    write(os.path.join(r, "maigret", "markw_rig99.log"), "Search by username markw_rig99 returned 2 accounts.\n")
    write(os.path.join(r, "holehe", ".email"), "mark@rigmail-services.com")
    # What an earlier check found, so the page can show what changed since.
    put_json(os.path.join(r, "enrich.json"), {"generated": (NOW - timedelta(days=12)).astimezone().isoformat(), "profiles": [
        {"platform": "Tinder", "handle": "markw_rig99", "name": "Mark", "place": "", "age": 41, "url": "https://tinder.com/@markw_rig99"},
        {"platform": "Threads", "handle": "markw_rig99", "name": "Mark Williams", "place": "", "url": "https://www.threads.com/@markw_rig99"}]})
    write(os.path.join(r, "holehe", "holehe_1_mark@rigmail-services.com_results.csv"),
          "name,domain,method,frequent_rate_limit,rateLimit,exists,emailrecovery,phoneNumber,others\n"
          "instagram,instagram.com,register,False,False,True,,,\nsnapchat,snapchat.com,register,False,False,True,,,\n"
          "spotify,spotify.com,register,False,False,False,,,\n")
    put_json(os.path.join(r, "twilio.json"), {
        "phone_number": "+14155550132", "caller_name": {"caller_name": "LINDQVIST,PETER", "caller_type": "CONSUMER", "error_code": None},
        "line_type_intelligence": {"type": "nonFixedVoip", "carrier_name": "Google (Grand Central) - SVR", "error_code": None}})
    put_json(os.path.join(r, "exif.json"), [
        {"SourceFile": "mark_rig.jpg", "Make": "Apple", "Model": "iPhone 13", "DateTimeOriginal": "2019:06:14 18:22:05",
         "GPSPosition": "55 deg 36' 18.00\" N, 13 deg 0' 13.00\" E", "Software": "Adobe Photoshop 24.1"},
        {"SourceFile": "mark_beach.jpg", "Make": "Apple", "Model": "iPhone 13", "DateTimeOriginal": "2019:07:02 12:10:44",
         "GPSPosition": "55 deg 25' 40.00\" N, 13 deg 49' 12.00\" E"}, {"SourceFile": "mark_office.png"}])
    # What the photo lookups would leave behind: the towns, and pages that use the first photo.
    put_json(os.path.join(r, "photos.json"), {
        "towns": {"55.61,13.00": {"name": "Malmo, Sweden", "country": "SE"}, "55.43,13.82": {"name": "Ystad, Sweden", "country": "SE"}},
        "web": {sha256(os.path.join(d, "images", "mark_rig.jpg")): {"guess": "offshore worker", "more": 0, "pages": [
            {"url": "https://sailing-club.example/members/peter-lindqvist", "title": "Peter Lindqvist, Malmo Sailing Club", "whole": True},
            {"url": "https://scam-warnings.example/thread/8812", "title": "Same photos used by \"James Carter\" on Tinder", "whole": True}]}},
        "read": {sha256(os.path.join(d, "images", "mark_beach.jpg")): {"handles": ["peter.lindqvist.sail"], "qr": [], "mark": "", "text": ""}},
        "people": {"faces": {"mark_rig.jpg": 1, "mark_beach.jpg": 1, "mark_office.png": 1}, "pairs": [["mark_beach.jpg", "mark_office.png", 0.79], ["mark_beach.jpg", "mark_rig.jpg", 0.38], ["mark_office.png", "mark_rig.jpg", 0.77]]},
        "checks": [{"name": "Photo places 1", "status": "ok"}, {"name": "Photo places 2", "status": "ok"}, {"name": "Image search mark_rig.jpg", "status": "ok"}]})
    run_log(d, [("sherlock", 74, "2 handle(s), 0 failed"), ("maigret", 212, "1 handle(s), 0 failed"), ("holehe", 38, "exit 0"), ("twilio", 1, "line type and caller name")])
    return d


def build_james(home):
    d = new_case(home, "example-james", ["james_main.jpg"], title="James from Tinder", name="James Carter", location="Denver, CO", platform="Tinder",
                 usernames=["james.rig.life"], phone="(415) 555-0132", wallets=["TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE"])
    sherlock(d, "james.rig.life", {"Instagram": "https://www.instagram.com/{}"})
    run_log(d, [("sherlock", 41, "1 handle(s), 0 failed")])
    return d


def build_sam(home):
    d = new_case(home, "example-sam", ["sam_hike.jpg"], title="Sam from Bumble", name="Sam Keller", location="Boulder, CO", platform="Bumble",
                 usernames=["sam_k_travels"])
    sherlock(d, "sam_k_travels", {"Instagram": "https://www.instagram.com/{}", "Strava": "https://www.strava.com/athletes/{}"})
    run_log(d, [("sherlock", 39, "1 handle(s), 0 failed")])
    return d


READER = {"verdict": "scam", "sure": True, "certainty": 21.0, "says": "A petroleum engineer on an oil rig", "wants": "$2,000 in gift cards, and later the code from a text message.", "line": 70,
          "quote": "My bank account is frozen while I am offshore. I need you to send $2,000 by gift cards today, I will pay you back double when I land", "model": "example text, written for this demo", "read": 131}
REVIEW = {
    "risk_level": "very_high", "model": "example text, written for this demo",
    "summary": "This conversation follows a romance-scam script closely. Mark declared love on the second day, has a reason why he can never appear on "
               "video, and moved the chat off the app. He then asked for gift cards for a customs fee, and when that failed he pitched a trading site.",
    "tactics": [{"name": "Advance-fee request", "quote": "I need you to send $2,000 by gift cards today"},
                {"name": "Secrecy", "quote": "Please don't tell your family about us yet"},
                {"name": "Guilt after a refusal", "quote": "If you trusted me you would help"}],
    "inconsistencies": ["He says he is in the Gulf, but is active through the Houston night", "The network is too bad for video, but fine for all-day messaging"],
    "in_their_favour": ["He is polite and replies consistently"],
    "next_steps": ["Ask for a live video call this week", "Do not send money, cards, crypto or codes", "Report the profile to Hinge"]}


def services(case_id):
    """The tests' canned answers, with the demo's own invented second identity for Mark and an ordinary history for Sam."""
    if case_id != "example-mark":
        years = 6 if case_id == "example-sam" else 0.1
        steam = "<profile><steamID64>1</steamID64><steamID>samk</steamID><realname>Sam Keller</realname><memberSince>March 4, 2014</memberSince><location>Boulder, Colorado, United States</location></profile>"
        return {**({"https://steamcommunity.com/": (200, steam, {})} if case_id == "example-sam" else {}),
                "https://api.github.com/users/": (404, {"message": "Not Found"}, {}),
                "https://www.reddit.com/user/": (200, {"data": {"created_utc": mock_services.NOW - years * 365 * 86400, "total_karma": int(700 * years)}}, {})}
    ago = lambda days: (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00Z")   # noqa: E731
    with open(os.path.join(ART, "mark_rig.jpg"), "rb") as f:
        photo = f.read()
    picture = (200, photo, {"Content-Type": "image/jpeg"})
    week = [(START + timedelta(days=n)).date().isoformat() for n in range(20)]
    weather = {"time": week, "temperature_2m_min": [17.0] * 20, "temperature_2m_max": [26.0] * 20, "precipitation_sum": [0.0] * 20, "snowfall_sum": [0.0] * 20}
    return {
        "https://www.gravatar.com/avatar/": picture, "https://avatars.githubusercontent.com/": picture, "https://cdn4.telesco.pe/": picture,
        "https://www.gravatar.com/": (200, {"entry": [{"displayName": "Peter L.", "currentLocation": "Malmo, Sweden", "accounts": []}]}, {}),
        "https://api.github.com/users/": (200, {"html_url": "https://github.com/markw_rig99", "name": "Peter Lindqvist", "location": "Malmo, Sweden",
                                                          "created_at": ago(30), "public_repos": 0, "followers": 1,
                                                          "avatar_url": "https://avatars.githubusercontent.com/u/1"}, {}),
        "https://api.github.com/users/markw_rig99/events": (200, [], {}),
        "https://t.me/markw_rig99": mock_services.ROUTES["https://t.me/markw_rig99"],
        "https://www.tiktok.com/@markw_rig99": (200, '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">' + json.dumps({"__DEFAULT_SCOPE__": {"webapp.user-detail": {
            "statusCode": 0, "userInfo": {"user": {"nickname": "Peter Lindqvist", "createTime": int((datetime.now() - timedelta(days=2400)).timestamp()), "signature": "Sailing, Malmo. ig: peter.lindqvist.sail",
                                                   "avatarLarger": "https://avatars.githubusercontent.com/u/2", "privateAccount": False}, "stats": {"followerCount": 214, "videoCount": 31}}}}}) + "</script>", {}),
        "https://linktr.ee/markw_rig99": (200, '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {
            "account": {"pageTitle": "Mark W", "createdAt": int((datetime.now() - timedelta(days=26)).timestamp() * 1000), "timezone": "Europe/Stockholm"},
            "links": [{"url": "https://www.quantum-fx-pro.com/register"}, {"url": "https://t.me/markw_rig99"}], "socialLinks": []}}}) + "</script>", {}),
        "https://tinder.com/@markw_rig99": (200, '<script>window.__data={"webProfile":' + json.dumps({"username": "markw_rig99", "user": {"name": "Mark", "birth_date": f"{NOW.year - 36}-01-05T00:00:00Z",
            "_id": f"{int((datetime.now() - timedelta(days=41)).timestamp()):08x}0000000000000000", "photos": [{"url": "https://avatars.githubusercontent.com/u/3"}] * 4, "jobs": [{"title": {"name": "Marine engineer"}}]}}) + "};</script>", {}),
        "https://dns.google/resolve?name=www.quantum-fx-pro.com&type=A": (200, {"Status": 0, "Answer": [{"data": "203.0.113.9"}]}, {}),
        "https://doh.opendns.com/": (200, mock_services.dns_reply(0, "146.112.61.108"), {}), "https://freedns.controld.com/": (200, mock_services.dns_reply(0, "0.0.0.0"), {}),
        "https://transparencyreport.google.com/": (200, ')]}\'\n\n[["sb.ssr",2,false,"quantum-fx-pro.com"]]', {}),
        "https://spamcalls.net/": (410, "", {}),
        "https://rdap.verisign.com/com/v1/domain/quantum-fx-pro.com": (200, {"events": [{"eventAction": "registration", "eventDate": ago(40)}], "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Registrar Ltd"]]],
            "entities": [{"roles": ["abuse"], "vcardArray": ["vcard", [["email", {}, "text", "abuse@registrar.example"], ["tel", {}, "uri", "tel:+1.5555550100"]]]}]}]}, {}),
        "https://web.archive.org/cdx/search/cdx?output=json&limit=-1&fl=timestamp,original&filter=statuscode:200&filter=mimetype:text/html&url=quantum-fx-pro.com": (200, [["timestamp", "original"], [ago(6)[:10].replace("-", "") + "101500", "https://www.quantum-fx-pro.com/"]], {}),
        "https://web.archive.org/cdx/search/cdx?output=json&limit=1&fl=timestamp&url=quantum-fx-pro.com": (200, [["timestamp"], [ago(31)[:10].replace("-", "") + "080000"]], {}),
        "https://web.archive.org/web/": (200, "<h1>Quantum FX Pro</h1><p>Smart trading since 2012</p><p>Silver plan: 2.5% daily profit for 30 days, minimum deposit $250</p><p>Regulated by the Financial Conduct Authority (FCA)</p>"
            '<p>Write to <a href="mailto:support.quantumfx@gmail.com">our team</a></p>', {}),
        "https://lyzem.com/": (200, '<p class="search-result-title"> <a href="https://t.me/example_scam_alerts">Example scam alerts</a> </p> <p class="search-result-descr"> <a href="x">Reported three times this month: markw_rig99, claims to work on a rig</a> </p>', {}),
        "https://api.adsbdb.com/": (200, {"response": {"flightroute": {"callsign_icao": "BAW283", "airline": {"name": "British Airways"}, "origin": {"municipality": "London", "iata_code": "LHR"}, "destination": {"municipality": "Los Angeles", "iata_code": "LAX"}}}}, {}),
        "https://archive-api.open-meteo.com/": (200, {"daily": weather}, {}),
        "https://www.usacallerlookup.com/": (200, {"complaints": {"total": 7, "first_seen": ago(300)[:10], "last_seen": ago(12)[:10], "top_subjects": [{"subject": "Impersonation"}]}}, {}),
        "https://sitecheck.sucuri.net/api/v3/?scan=quantum-fx-pro.com": (200, {"site": {"final_url": "https://www.quantum-fx-pro.com/"}, "scan": {"duration": 2}, "links": {"urls": ["/", "/?a=signup", "/?a=login", "/?a=faq"]}}, {}),
        "list:MetaMask/": {"blacklist": [f"fake-wallet-{i}.example" for i in range(200)] + ["quantum-fx-pro.com"]},
        "list:phishdestroy/": "\n".join([f"known-scam-{i}.example" for i in range(200)] + ["quantum-fx-pro.com"]),
        "https://wa.me/": (200, '<meta property="og:title" content="David Cole"><meta property="og:description" content="Business Account"><meta property="og:image" content="https://pps.whatsapp.net/v/x.jpg">', {}), "https://pps.whatsapp.net/": (404, b"", {}),
        "https://ipinfo.io/203.0.113.9": mock_services.ROUTES["https://ipinfo.io/203.0.113.9"],
        "https://ipinfo.io/": (200, {"city": "Malmo", "region": "Skane", "country": "SE", "org": "Example Broadband AB"}, {}),
    }


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    home = os.path.abspath(sys.argv[1])
    marker = os.path.join(home, ".catfish-demo")
    if os.path.isdir(home) and os.listdir(home) and not os.path.exists(marker):
        sys.exit(f"{home} already has other files in it, so nothing was changed")   # never clear a folder this script didn't make
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home, mode=0o700)
    write(marker, "Made by catfish-check demo. Safe to delete.\n")
    folders = [build_mark(home), build_james(home), build_sam(home)]
    sys.stdout, out = open(os.devnull, "w"), sys.stdout
    try:
        for d in folders:
            sys.argv = ["", d]
            chat.main()
            mock_services.install(enrich, services(os.path.basename(d)))
            enrich.CACHE = os.path.join(home, ".cache")
            enrich.main()
        path = os.path.join(folders[0], "results", "chat.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        put_json(path, dict(data, review=REVIEW, reader=READER))
        sys.argv = ["", "--all", home]
        dashboard.main()
    finally:
        sys.stdout.close()
        sys.stdout = out


if __name__ == "__main__":
    main()
