"""Tests for the extra sources, the second username scan, the photo lookups and the part that works out which accounts belong together."""

import base64
import csv
import http.server
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import correlate  # noqa: E402
import dashboard  # noqa: E402
import enrich  # noqa: E402
import mock_services  # noqa: E402
import photos  # noqa: E402
import problem_report  # noqa: E402
import sources  # noqa: E402
import whatsmyname  # noqa: E402
from test_checks import levels, mock_net, text_of  # noqa: E402

try:
    from PIL import Image
except ImportError:
    Image = None

NOW = int(time.time())
OLD = NOW - 5 * 365 * 86400


def page(body):
    return 200, body, {}


def script(tag_id, data):
    return page(f'<html><script id="{tag_id}" type="application/json">{json.dumps(data)}</script></html>')


# One real account per site, in the shape each service really answers with.
ACCOUNTS = {
    "Bluesky": {"https://public.api.bsky.app/": page({"handle": "markw.bsky.social", "displayName": "Mark Webb", "createdAt": "2023-05-01T00:00:00Z", "description": "Hiker", "followersCount": 12})},
    "Mastodon": {"https://mastodon.social/": page({"url": "https://mastodon.social/@markw", "display_name": "Mark Webb", "created_at": "2022-11-05T00:00:00.000Z", "note": "<p>Hiker</p>", "fields": [], "followers_count": 5})},
    "Keybase": {"https://keybase.io/": page({"them": [{"basics": {"ctime": OLD}, "profile": {"full_name": "Mark Webb", "location": "Leeds", "bio": None}, "pictures": None, "proofs_summary": {
        "by_presentation_group": {"github": [{"state": 1, "service_url": "https://github.com/markw"}, {"state": 2, "service_url": "https://github.com/broken"}]}}}]})},
    "Duolingo": {"https://www.duolingo.com/": page({"users": [{"name": "Mark Webb", "creationDate": OLD, "fromLanguage": "en", "learningLanguage": "es", "picture": "//simg-ssl.duolingo.com/ssr-avatars/1"}]})},
    "X": {"https://api.fxtwitter.com/": page({"code": 200, "user": {"name": "Mark Webb", "joined": "Tue Mar 21 20:50:14 +0000 2006", "location": "Leeds", "description": "Hiker", "followers": 3, "website": {"url": "https://webb.example"}}})},
    "Steam": {"https://steamcommunity.com/": page('<?xml version="1.0"?><profile><steamID64>7656</steamID64><steamID><![CDATA[mw]]></steamID><realname><![CDATA[Mark Webb]]></realname>'
                                                  "<memberSince>September 12, 2003</memberSince><location><![CDATA[Leeds, United Kingdom]]></location></profile>")},
    "Chess.com": {"https://api.chess.com/": page({"url": "https://www.chess.com/member/markw", "name": "Mark Webb", "joined": OLD, "last_online": NOW, "country": "https://api.chess.com/pub/country/GB"})},
    "Lichess": {"https://lichess.org/": page({"id": "markw", "createdAt": OLD * 1000, "seenAt": NOW * 1000, "profile": {"realName": "Mark Webb", "flag": "GB", "links": "https://webb.example"}})},
    "Docker Hub": {"https://hub.docker.com/": page({"full_name": "Mark Webb", "date_joined": "2016-01-02T00:00:00Z"})},
    "Hacker News": {"https://hacker-news.firebaseio.com/": page({"id": "markw", "created": OLD, "karma": 7, "about": "Hiker &amp; dad"})},
    "dev.to": {"https://dev.to/": page({"name": "Mark Webb", "joined_at": "Jan 23, 2016", "github_username": "markwebb", "website_url": None})},
    "Codeforces": {"https://codeforces.com/": page({"status": "OK", "result": [{"firstName": "Mark", "lastName": "Webb", "registrationTimeSeconds": OLD, "country": "United Kingdom"}]})},
    "Gravatar": {"https://api.gravatar.com/": page({"display_name": "Mark Webb", "profile_url": "https://gravatar.com/markw", "location": "Leeds", "verified_accounts": [{"url": "https://github.com/markw", "is_hidden": False}]})},
    "TikTok": {"https://www.tiktok.com/": script("__UNIVERSAL_DATA_FOR_REHYDRATION__", {"__DEFAULT_SCOPE__": {"webapp.user-detail": {"statusCode": 0, "userInfo": {
        "user": {"nickname": "Mark Webb", "createTime": OLD, "signature": "Hiker", "avatarLarger": "", "privateAccount": False}, "stats": {"followerCount": 9, "videoCount": 2}}}}})},
    "YouTube": {"https://www.youtube.com/": page('<meta property="og:title" content="Mark Webb"><script>{"joinedDateText":{"content":"Joined Aug 28, 2010"},"country":"United Kingdom"}</script>')},
    "SoundCloud": {"https://soundcloud.com/": page('<script>window.__sc_hydration = [{"hydratable":"user","data":{"username":"mw","full_name":"Mark Webb","city":"Leeds","country_code":"GB"}}];</script>')},
    "Linktree": {"https://linktr.ee/": script("__NEXT_DATA__", {"props": {"pageProps": {"account": {"pageTitle": "Mark Webb", "createdAt": OLD * 1000, "timezone": "Europe/London"}, "links": [{"url": "https://instagram.com/webb.mark"}], "socialLinks": []}}})},
    "about.me": {"https://about.me/": page('<meta property="og:title" content="Mark Webb on about.me"><script>{"location":"Leeds"}</script>')},
    "Reddit archive": {"https://arctic-shift.photon-reddit.com/": page({"data": [{"author": "MarkW", "_meta": {"earliest_comment_at": OLD, "last_comment_at": NOW, "num_comments": 4}}]})},
}
ACCOUNTS.update({
    "Freelancer": {"https://www.freelancer.com/": page({"status": "success", "result": {"users": {"1": {"public_name": "Mark Webb", "registration_date": OLD, "location": {"city": "Leeds", "country": {"name": "United Kingdom", "code": "gb"}},
                                                                                                     "timezone": {"timezone": "Europe/London"}, "avatar_large_cdn": "//cdn6.f-cdn.com/img/unknown.png", "role": "employer"}}}})},
    "Calendly": {"https://calendly.com/": page({"name": "Mark Webb", "timezone": "Europe/London", "description": "Welcome to my Calendly scheduling page."})},
    "HackerRank": {"https://www.hackerrank.com/": page({"model": {"username": "markw", "name": "Mark Webb", "country": "United Kingdom", "created_at": "2012-06-29T18:46:51.000Z"}})},
    "Mixcloud": {"https://api.mixcloud.com/": page({"url": "https://www.mixcloud.com/markw/", "name": "Mark Webb", "created_time": "2009-03-10T20:16:15Z", "city": "Leeds", "country": "United Kingdom"})},
    "Dailymotion": {"https://api.dailymotion.com/": page({"screenname": "Mark Webb", "country": "GB", "created_time": OLD, "url": "https://www.dailymotion.com/markw"})},
    "Wattpad": {"https://www.wattpad.com/": page({"name": "Mark Webb", "createDate": "2016-07-04T15:59:21Z", "location": "Leeds"})},
    "Minds": {"https://www.minds.com/": page({"status": "success", "channel": {"name": "Mark Webb", "time_created": str(OLD), "city": "Leeds", "social_profiles": [{"key": "twitter", "value": "https://twitter.com/mw"}]}})},
    "eToro": {"https://www.etoro.com/": page({"firstName": "Mark", "lastName": "Webb", "allowDisplayFullName": True, "languageIsoCode": "en-GB"})},
    "Vivino": {"https://api.vivino.com/": page({"alias": "Mark Webb", "address": {"state": "Leeds", "country": "gb"}})},
    "Speedrun": {"https://www.speedrun.com/": page({"data": [{"weblink": "https://www.speedrun.com/users/markw", "signup": "2016-06-01T06:11:22Z", "location": {"country": {"code": "gb", "names": {"international": "United Kingdom"}}}}]})},
    "Trello": {"https://api.trello.com/": page({"id": "4da39c0243b4552a3b01f5ec", "fullName": "Mark Webb", "url": "https://trello.com/u/markw"})},
    "Substack": {"https://substack.com/": page({"name": "Mark Webb", "profile_set_up_at": "2021-05-16T17:50:28.417Z", "userLinks": []})},
    "Hugging Face": {"https://huggingface.co/": page({"_id": "5dd96eb166059660ed1ee413", "fullname": "Mark Webb"})},
    "Twitch": {"https://decapi.me/twitch/creation/": page("2012-11-03"), "https://decapi.me/twitch/avatar/": page("https://static-cdn.jtvnw.net/x.png")},
    "iNaturalist": {"https://api.inaturalist.org/": page({"results": [{"login": "markwebb99", "name": "Someone Else"}, {"login": "MarkW", "name": "Mark Webb", "created_at": "2012-01-17T12:59:35+00:00"}]})},
    "Pinterest": {"https://www.pinterest.com/": page('<meta content="Mark Webb (markw) - Profile | Pinterest" name="og:title" property="og:title"/><meta content="Mark Webb | Hiker" property="og:description"/>')},
    "PayPal.Me": {"https://www.paypal.com/": page('<meta property="og:title" content="Pay Mark Webb using PayPal.Me">')},
})
ACCOUNTS.update({
    "Tinder": {"https://tinder.com/": page('<script>window.__data={"webProfile":' + json.dumps({"username": "markw", "user": {"name": "Mark Webb", "birth_date": "1980-12-26T04:25:49.435Z", "_id": "5da39c0243b4552a3b01f5ec", "badges": [{"type": "selfie_verified"}],
        "photos": [{"url": "https://images-ssl.gotinder.com/x.jpeg"}], "jobs": [{"title": {"name": "Welder"}, "company": {"name": "Rig Co"}}], "schools": [{"name": "Leeds"}]}}) + '};</script>')},
    "InterPals": {"https://interpals.net/": page('<h1 class="x"> Mark Webb </h1><span class="a"> 45 <i class="fa"></i></span><i data-lucide="map-pin"></i><span class="b">Leeds, United Kingdom</span>')},
    "DateInAsia": {"https://www.dateinasia.com/": page('<meta name="description" content="Hiker"/><div><div>Age:</div> <div class="y">45</div></div><div> <div>Location:</div> <div> Cebu, Philippines </div></div><div><div>Relationship status:</div><div>Married</div></div>')},
    "Threads": {"https://www.threads.com/": page('<meta property="og:title" content="Mark Webb (&#064;markw) &#x2022; Threads, Say more"/><meta property="og:description" content="12 Followers &#x2022; 3 Threads &#x2022; Hiker. See the latest conversations with &#064;markw."/>')},
    "Flickr": {"https://www.flickr.com/": page('<meta property="og:title" content="Mark Webb"><script>{"person-public-profile-models":[{"data":{"joinedDate":{"data":"1093191620","x":1},"city":"Leeds","country":"United Kingdom","hometown":"","occupation":"Welder","profileDescription":"Hi","twitter":"mw"}}]}</script>')},
    "Letterboxd": {"https://letterboxd.com/": page("<rss><channel><title>Letterboxd - Mark Webb</title><item><pubDate>Sun, 20 Dec 2026 11:26:08 +1300</pubDate></item></channel></rss>")},
    "Clubhouse": {"https://www.clubhouse.com/": script("__NEXT_DATA__", {"props": {"pageProps": {"routeProps": {"user": {"full_name": "Mark Webb", "username": "markw", "bio": "Hiker", "twitter_username": "mw", "photo_url": "https://x.example/p"}}}}})},
    "Kick": {"https://kick.com/": page({"slug": "markw", "followers_count": 4, "user": {"username": "markw", "bio": "Hi", "instagram": "mw/", "twitter": ""}, "chatroom": {"created_at": "2022-10-22T06:59:51.000000Z"}})},
    "Spotify": {"https://open.spotify.com/": page('<meta property="og:title" content="Mark Webb"/><meta property="og:image" content="https://i.scdn.co/image/x"/>')},
    "GitLab": {"https://gitlab.com/": page([{"username": "markw", "name": "Mark Webb", "avatar_url": "https://secure.gravatar.com/avatar/x"}])},
    "Earlier X names": {"https://api.memory.lol/": page({"accounts": [{"id": 1, "screen_names": {"kpopfan_99": ["2015-01-01", "2020-02-02"], "markw": ["2024-05-05", "2026-07-15"]}}]})},
})
OSU = {"user": {"username": "markw", "join_date": "2015-01-27T09:56:00+00:00", "location": "Leeds", "occupation": "Welder", "country_code": "GB", "website": None, "twitter": "mw", "avatar_url": "https://a.ppy.sh/1?2.jpeg"}}
ACCOUNTS.update({
    "Disqus": {"https://disqus.com/": page({"code": 0, "response": {"username": "markw", "name": "Mark Webb", "joinedAt": "2010-10-17T03:38:14", "location": "Leeds, UK", "about": "Hiker", "url": "", "numPosts": 7, "avatar": {"isCustom": False}}})},
    "Gettr": {"https://api.gettr.com/": page({"rc": "OK", "result": {"data": {"username": "markw", "nickname": "Mark Webb", "cdate": "1625097600000", "location": "Leeds", "dsc": "Hiker"}}})},
    "WordPress": {"https://public-api.wordpress.com/": page({"ID": 1, "name": "Mark&#039;s blog", "description": "Hikes", "URL": "https://markw.wordpress.com"}), "https://public-api.wordpress.com/rest/v1.1/sites/markw.wordpress.com/posts": page({"posts": [{"date": "2009-05-05T10:00:00+00:00"}]})},
    "Imgur": {"https://api.imgur.com/": page({"id": 1, "username": "markw", "bio": "Hiker", "created_at": "2013-09-19T22:16:09Z"})},
    "DeviantArt": {"https://www.deviantart.com/": page('<script>x={\\"joinDate\\":\\"2004-05-06T10:11:12-0700\\",\\"countrycode\\":\\"GB\\",\\"age\\":45,\\"tagline\\":\\"Hiker\\"}</script>')},
    "Tumblr": {"https://www.tumblr.com/": page('<meta property="og:title" content="Mark Webb (@markw) on Tumblr"><meta property="og:description" content="Hiker"><meta property="og:image" content="https://64.media.tumblr.com/x.png">')},
    "osu!": {"https://osu.ppy.sh/": page('<div data-initial-data="' + json.dumps(OSU).replace('"', "&quot;") + '"></div>')},
    "Untappd": {"https://untappd.com/": page('<meta property="og:title" content="Mark Webb"><p class="location">Leeds, UK</p>')},
    "TradingView": {"https://www.tradingview.com/": page('{"date_joined":1262304000,"last_login":1790000000,"ideas_total":3}')},
    "Farcaster": {"https://api.warpcast.com/": page({"result": {"user": {"fid": 3, "username": "markw", "displayName": "Mark Webb", "pfp": {"url": "https://i.example/x.png"}, "profile": {"bio": {"text": "Hiker"}, "location": {"description": "Leeds"}}, "connectedAccounts": [{"platform": "x", "username": "mw"}]}, "extras": {"ethWallets": ["0x1"]}}})},
})
ACCOUNTS.update({
    "AllMyLinks": {"https://allmylinks.com/": page('<a href="https://instagram.com/markw">x</a><script type="application/ld+json"> {"@type":"ProfilePage","dateCreated":"2018-05-20T15:03:16-04:00","mainEntity":{"@type":"Person","name":"Mark Webb"}}</script>')},
    "Bio Site": {"https://bio.site/": page('<meta property="og:title" content="Mark Webb — Bio Sites">{"url":"https:\\u002F\\u002Fx.com\\u002Fmarkw"}')}, "Matrix": {"https://matrix.org/": page({"displayname": "Mark Webb"})},
    "BandLab": {"https://www.bandlab.com/": page({"username": "markw", "name": "Mark Webb", "createdOn": "2016-10-06T23:08:28Z", "place": {"name": "Leeds, UK"}, "about": "Hiker", "picture": {"isDefault": False, "url": "https://images.cdn.bandlab.com/x/"}, "links": {}})},
    "Fansly": {"https://apiv3.fansly.com/": page({"success": True, "response": [{"id": "1", "username": "MarkW", "displayName": "Mark Webb", "about": "ig: mw", "location": "Leeds", "followCount": 3, "lastSeenAt": 1798046897000, "profileSocials": []}]})},
    "Audiomack": {"https://audiomack.com/": page('<meta property="og:title" content="Mark Webb - Listen Free on Audiomack"><script type="application/ld+json">{"@type":"MusicGroup","name":"Mark Webb","location":{"@type":"Place","name":"Leeds, UK"},"sameAs":["https://x.com/mw"]}</script>'
        '<script>\\"created\\":\\"1535589213\\" \\"created\\":\\"1551462027\\"</script><span>Member Since:</span><span class="v"> <!-- -->Mar &#x27;19</span>')},
    "Myspace": {"https://myspace.com/": page('<title>Mark Webb (markw) on Myspace</title><div class="location_white location " data-display-text="Leeds, UK"></div><div id="aboutMe" class=""><div class="" data-x="1"> Hiker </div></div><meta property="og:image" content="https://content.myspacecdn.com/x.jpg">')},
    "OpenStreetMap": {"https://www.openstreetmap.org/": page("<title>markw | OpenStreetMap</title><dt>Mapper since:</dt> <dd class='x'>August 24, 2008</dd>"),
        "https://api.openstreetmap.org/": page({"changesets": [{"min_lat": 53.8, "max_lat": 53.81, "min_lon": -1.55, "max_lon": -1.54, "created_at": "2026-12-01T10:00:00Z"}] * 6 + [{"min_lat": -80, "max_lat": 80, "min_lon": -170, "max_lon": 170}]}),
        "https://nominatim.openstreetmap.org/reverse": page({"address": {"city": "Leeds", "country": "United Kingdom", "country_code": "gb"}})},
    "Lemmy": {"https://lemmy.world/": page({"person_view": {"person": {"name": "markw", "display_name": "Mark Webb", "published": "2023-06-01T07:01:45.388375Z", "bio": "Hiker"}}})},
    "Fandom": {"https://community.fandom.com/": page({"query": {"users": [{"userid": 8, "name": "Markw", "editcount": 12, "registration": "2012-09-01T23:24:42Z"}]}}), "https://services.fandom.com/": page({"users": {"8": {"name": "Mark Webb", "location": "Leeds, UK", "occupation": "Welder", "twitter": "mw"}}})},
    "Instructables": {"https://www.instructables.com/": page('<meta property="og:title" content="markw"/><meta property="og:description" content="Hiker"/><script>{"socialHandles":[{"handle":"mw","title":"Instagram"}],"location":"Leeds, UK","followersCount":1}</script>')},
    "Strava": {"https://www.strava.com/": page('<script id="__NEXT_DATA__">{"props":{"pageProps":{"athlete":{"id":"3002368","firstName":"mark","lastName":"webb","profileImageUrl":"https://d.example/large.png","hasDefaultProfileImage":true,"badge":{"badgeType":"Free"},"location":{"city":"Leeds","country":"United Kingdom"}},"x":1}}}</script>')},
})
ACCOUNTS.update({
    "crates.io": {"https://crates.io/": page({"user": {"id": 1, "login": "markw", "name": "Mark Webb", "avatar": "https://avatars.githubusercontent.com/u/1", "url": "https://github.com/markw", "created_at": "2015-07-09T03:55:40Z"}})},
    "RubyGems": {"https://rubygems.org/": page([{"name": "a-gem"}]), "https://rubygems.org/api/v1/profiles/": page({"id": 1, "handle": "markw", "email": "mark@rig-co.example"})},
    "npm": {"https://registry.npmjs.org/": page({"objects": [{"package": {"name": "a-package", "maintainers": [{"username": "markw", "email": "mark@rig-co.example"}, {"username": "other", "email": "other@else.example"}]}}], "total": 3})},
})
NO_NAME = {"RubyGems", "npm", "OpenStreetMap", "Instructables", "WordPress", "Imgur", "DeviantArt", "osu!", "TradingView", "Hacker News", "Reddit archive", "Speedrun", "Twitch", "DateInAsia", "Kick", "Earlier X names"}
NO_DATE = {"RubyGems", "npm", "Bio Site", "Matrix", "Fansly", "Myspace", "Instructables", "Strava", "Tumblr", "Untappd", "Farcaster", "InterPals", "DateInAsia", "Threads", "Letterboxd", "Clubhouse", "Spotify", "GitLab", "Earlier X names", "Gravatar", "SoundCloud", "about.me", "Calendly", "eToro", "Vivino", "Pinterest", "PayPal.Me"}   # these don't say when the account was made


class Profiles(unittest.TestCase):
    def look(self, routes=None, user="markw", **case):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://api.github.com/users/": (404, {}, {}), "https://www.reddit.com/user/": (404, {}, {}), **(routes or {})}):
            os.makedirs(os.path.join(d, "images"))
            return enrich.profile_checks(dict({"usernames": [user]}, **case), d), list(enrich.CHECKS)

    def test_a_name_nobody_has_is_found_nowhere_and_every_site_answers(self):
        found, checks = self.look()
        self.assertEqual(found, [])
        self.assertEqual([c for c in checks if c["status"] != "ok"], [])

    def test_every_site_is_read(self):
        for site, routes in ACCOUNTS.items():
            found, checks = self.look(routes)
            self.assertEqual([p["platform"] for p in found], [site], (site, [c for c in checks if c["status"] == "error"]))
            if site not in NO_NAME:
                self.assertEqual(found[0]["name"], "Mark Webb", site)
            self.assertEqual(bool(found[0]["created"]), site not in NO_DATE, site)
            self.assertTrue(found[0]["url"].startswith("https://"), site)
        names = {c["name"].split(" @")[0] for c in self.look(user="mark.w_1")[1]}
        self.assertFalse(names & {"Docker Hub", "Lichess", "X", "Bluesky"})   # they don't allow such a name, so nobody has it there
        self.assertIn("TikTok", names)

    def test_a_refusal_is_not_a_no(self):
        sites = {re.match(r"https://[^/]+/", k).group(0) for r in ACCOUNTS.values() for k in r}
        for status, body in ((403, "go away"), (429, None), (500, None), (200, "<html>Prove you're human</html>")):
            found, checks = self.look({s: (status, body, {}) for s in sites})
            self.assertEqual(found, [], status)
            silent = [c["name"] for c in checks if c["status"] == "ok" and not c["name"].startswith(("Well-known", "GitHub", "Reddit @", "Telegram"))]
            self.assertEqual(silent if status != 200 else [n for n in silent if not n.startswith("Hacker News")], [], status)

    def test_x_says_not_found_about_everyone_when_it_is_busy(self):
        gone = (404, {"code": 404, "message": "User not found", "user": None}, {})
        for control, status in (({}, "ok"), ({"https://api.fxtwitter.com/nasa": gone}, "error")):
            _, checks = self.look(control)
            self.assertEqual(next(c["status"] for c in checks if c["name"].startswith("X @")), status)

    def test_a_different_name_and_a_new_account_are_pointed_out(self):
        new = {"https://api.chess.com/": page({"url": "https://www.chess.com/member/markw", "name": "Peter Lind", "joined": NOW - 9 * 86400})}
        found, _ = self.look(new, name="Mark Webb")
        self.assertIn("differs from the name they gave", text_of(found[0]))
        self.assertIn("only 9 days old", text_of(found[0]))

    def test_the_official_account_of_somebody_known(self):
        found, _ = self.look({"https://www.wikidata.org/w/api.php?action=query": page({"query": {"search": [{"title": "Q1"}]}}),
                              "https://www.wikidata.org/w/api.php?action=wbgetentities": page({"entities": {"Q1": {"labels": {"en": {"value": "Mark Star"}}, "descriptions": {"en": {"value": "actor"}}}}})})
        self.assertEqual(found[0]["signals"][0]["tag"], "famous")
        self.assertIn("Mark Star (actor)", text_of(found[0]))

    def test_placeholder_pictures_are_not_saved(self):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://pics.example/": (200, mock_services.PNG, {"Content-Type": "image/png"})}):
            os.makedirs(os.path.join(d, "images"))
            for url, kept in (("https://pics.example/me.png", True), ("https://pics.example/noavatar.png", False), ("http://pics.example/me.png", False)):
                self.assertEqual(bool(sources.profile(d, {}, "bob", "Steam", {"image": url}).get("image")), kept, url)


class Email(unittest.TestCase):
    def look(self, routes=None, addr="mark@gmail.com"):
        with tempfile.TemporaryDirectory() as d, mock_net({"https://www.gravatar.com/": (404, None, {}), "https://api.stopforumspam.org/": page({"success": 1, "email": {"appears": 0}}), **(routes or {})}):
            os.makedirs(os.path.join(d, "images"))
            return enrich.email_checks({"email": addr}, d)

    def test_leaks_show_dates_and_never_which_sites(self):
        out = self.look({"https://leakcheck.io/": page({"success": True, "found": 3, "sources": [{"name": "Embarrassing.example", "date": "2017-03"}, {"name": "Other.example", "date": "2020-01"}, {"name": "Undated.example", "date": ""}]})})
        self.assertIn("in use since 2017", text_of(out))
        self.assertNotIn("example", json.dumps(out))
        self.assertEqual([e["date"] for e in out["events"]], ["2017-03-01"])
        self.assertIn("Not in any known data leak", text_of(self.look()))

    def test_published_code_gives_a_name_and_a_username(self):
        def hit(mail, name, login):
            return {"commit": {"author": {"email": mail, "name": name}}, "author": {"login": login}}
        out = self.look({"https://api.github.com/search/commits": page({"items": [hit("mark@gmail.com", "Peter Lind", "PLind"), hit("other@gmail.com", "Someone Else", "else")]})})
        self.assertEqual((out["alt_handles"], out["accounts"], out["names"]), (["plind"], ["https://github.com/PLind"], [{"source": "Code published with the email", "name": "Peter Lind"}]))
        out = self.look({"https://api.github.com/search/commits": page({"items": [hit("mark@gmail.com", "Your Name", "")]})})
        self.assertEqual((out["alt_handles"], out["names"]), ([], []))


class PhoneNumbers(unittest.TestCase):
    def look(self, number, routes=None):
        with mock_net(routes):
            return enrich.phone_checks({"phone": number, "region": "US"})

    def test_complaints_are_added_up_once(self):
        out = self.look("+1 415 555 0132", {"https://www.usacallerlookup.com/": page({"complaints": {"total": 18, "first_seen": "2024-01-02", "last_seen": "2026-08-01", "top_subjects": [{"subject": "Impostor"}]}}),
                                           "https://opendata.fcc.gov/": page([{"n": "19", "last": "2026-05-05T00:00:00"}])})
        self.assertEqual([s["level"] for s in out["signals"]], ["warn"])
        self.assertIn("19 people complained", text_of(out))
        self.assertIn("Callers can fake the number", text_of(out))
        self.assertEqual(levels(self.look("+1 415 555 0132", {"https://opendata.fcc.gov/": page([{"n": "1"}])})), ["info"])

    def test_who_the_block_of_numbers_belongs_to(self):
        self.assertNotIn("voip_block", self.look("+1 415 555 0132"))
        xml = "<root><prefixdata><x>A</x><company-name>PACIFIC BELL - CA</company-name></prefixdata><prefixdata><x>0</x><company-name>BANDWIDTH.COM CLEC, LLC - CA</company-name></prefixdata></root>"
        out = self.look("+1 415 555 0132", {"https://www.localcallingguide.com/": page(xml)})
        self.assertIn("Bandwidth.Com", out["voip_block"])
        self.assertIn("this is a hint", text_of(out))

    def test_throwaway_numbers(self):
        self.assertEqual(levels(self.look("+1 500 555 0006")), ["bad"])
        self.assertEqual(levels(self.look("+1 500 555 0006", {"list:number-list.json": {"15005550006": "2021-01-01"}})), ["info"])   # long enough ago to have a new owner
        self.assertEqual(self.look("+44 7700 900123")["signals"], [])


class Lists(unittest.TestCase):
    def links(self, *links, routes=None):
        with mock_net({"https://rdap.org/domain/": page({"events": [{"eventAction": "registration", "eventDate": "2015-01-01T00:00:00Z"}]}), **(routes or {})}):
            return enrich.link_checks({"links": list(links)}), list(enrich.CHECKS)

    def test_one_list_is_a_caution_and_two_are_serious(self):
        two = {"list:MetaMask/": {"blacklist": [f"fake-{i}.example" for i in range(150)] + ["shop.example"]}, "list:Spam404/": "\n".join([f"x-{i}.example" for i in range(150)] + ["shop.example"])}
        for routes, level in (({"list:MetaMask/": two["list:MetaMask/"]}, "warn"), (two, "bad"), ({}, None)):
            out, _ = self.links("https://www.shop.example/pay", routes=routes)
            hit = [s for s in out[0]["signals"] if "scam list" in s["text"]]
            self.assertEqual([s["level"] for s in hit], [level] if level else [])
        self.assertIn("MetaMask and Spam404", text_of(self.links("shop.example", routes=two)[0][0]))

    def test_a_scam_site_behind_a_short_link(self):
        there = {"https://bit.ly/abc": (301, b"", {"Location": "https://www.known-scam-7.example/register"})}
        out, _ = self.links("https://bit.ly/abc", routes=there)
        self.assertEqual(out[0]["domain"], "known-scam-7.example")
        self.assertIn("separate scam lists", text_of(out[0]))

    def test_all_the_ways_a_list_is_written(self):
        for site in ("fake-wallet-7.example", "fake-dot-7.example", "old-scam-7.example", "shady-shop-7.example", "drainer-7.example", "known-scam-7.example"):
            out, checks = self.links(site)
            self.assertTrue([s for s in out[0]["signals"] if "scam list" in s["text"]], site)
            self.assertEqual([c for c in checks if c["name"].startswith("Scam list") and c["status"] != "ok"], [])

    def test_big_sites_are_never_judged_by_a_list(self):
        routes = {"list:": "\n".join([f"x-{i}.example" for i in range(150)] + ["docs.google.com", "google.com", "bit.ly"])}
        self.assertNotIn("scam list", text_of(self.links("https://docs.google.com/forms/d/1", routes=routes)[0][0]))

    def test_a_list_that_fails_is_not_checked_and_an_old_copy_is_used(self):
        with mock_net({"list:Spam404/": "<html>moved</html>"}):
            on, n = sources.scam_lists({"known-scam-7.example"})
            self.assertEqual((n, "Spam404" in on["known-scam-7.example"]), (len(sources.SCAM_LISTS), False))   # one of them failed, and one comes with the program
            self.assertEqual([c["status"] for c in enrich.CHECKS if c["name"] == "Scam list: Spam404"], ["error"])
            path = os.path.join(enrich.CACHE, "lists", "scam-metamask.txt")
            os.utime(path, (NOW - 30 * 86400,) * 2)
            enrich.OFFLINE, enrich.fetch_list = True, sources.fetch_list
            self.assertEqual(sources.scam_lists({"fake-wallet-7.example"})[0], {"fake-wallet-7.example": ["MetaMask"]})

    def test_cloudflare_blocks_it(self):
        blocked = page({"Status": 0, "Answer": [{"data": "0.0.0.0"}], "Comment": ["EDE(16): Censored"]})
        self.assertIn("The safety filter of Cloudflare blocks", text_of(self.links("shop.example", routes={"https://security.cloudflare-dns.com/": blocked})[0][0]))
        self.assertNotIn("Cloudflare", text_of(self.links("shop.example")[0][0]))

    def test_the_oldest_certificate_stands_in_for_a_missing_date(self):
        young = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%dT00:00:00")
        out, _ = self.links("shop.co.example", routes={"https://rdap.org/domain/": (404, {}, {}), "https://crt.sh/": page([{"not_before": young}, {"not_before": "2026-12-20T00:00:00"}])})
        self.assertIn("Oldest certificate", [f["label"] for f in out[0]["facts"]])

    def test_a_hidden_connection_says_nothing_about_a_place(self):
        for ip, what in (("198.51.100.7", "Tor"), ("192.0.2.44", "VPN"), ("198.19.0.1", "hosting company"), ("203.0.113.50", "")):
            with mock_net():
                h = {"origin_ip": ip, "facts": [], "signals": []}
                enrich.header_geo(h)
                self.assertEqual(("Connection" in [f["label"] for f in h["facts"]], h["ip_country"] == ""), (bool(what),) * 2, ip)


class Wallets(unittest.TestCase):
    BAD = "0x00000000000000000000000000000000000bAD01"

    def look(self, address, routes=None):
        with mock_net(routes):
            return enrich.wallet_checks({"wallets": [address]})[0]

    def test_sanctions_and_scam_lists(self):
        self.assertIn("US sanctions list", text_of(self.look("0x8589427373D6D84E98730D7795D8f6f8731FDA16")))
        self.assertNotIn("sanctions", text_of(self.look("0x742d35Cc6634C0532925a3b844Bc454e4438f44e")))
        w = self.look(self.BAD)
        self.assertIn("On the ScamSniffer and MyEtherWallet lists of scam wallets", text_of(w))
        self.assertIn("Fake giveaway", [f["value"] for f in w["facts"]])

    def test_what_other_services_know(self):
        plain = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e"
        w = self.look(plain, {"https://api.gopluslabs.io/": page({"code": 1, "result": {"phishing_activities": "1", "data_source": "SlowMist"}}),
                              "https://api.web3.bio/": page([{"platform": "ens", "identity": "bob.eth", "links": {"twitter": {"link": "https://x.com/bob"}}}])})
        self.assertIn("links it to phishing (reported by SlowMist)", text_of(w))
        self.assertEqual(w["accounts"], ["https://x.com/bob"])
        self.assertEqual([s for s in self.look(plain)["signals"] if s["level"] == "bad"], [])

    def test_ton(self):
        w = self.look("EQCD39VS5jcptHL8vMjEXrzGaRcCVYto7HUn4bpAOg8xqB2N")
        self.assertEqual((w["chain"], [f["value"] for f in w["facts"]][0]), ("TON", "3.20 TON"))


class Story(unittest.TestCase):
    def items(self, routes=None, env=None, **case):
        with mock_net(routes), mock.patch.dict(os.environ, env or {}):
            return {i["title"]: i for i in enrich.story_checks(dict({"name": "Mark Webb"}, **case))["items"]}

    def test_licence_registers(self):
        rows = page([{"firstname": "MARK", "lastname": "WEBB", "licensetype": "RN", "licensestatusdescription": "Active", "city": "DENVER", "licensefirstissuedate": "2011-05-01"},
                     {"firstname": "MARKUS", "lastname": "WEBB", "licensetype": "DEN", "licensestatusdescription": "Active"}])
        got = self.items({"https://data.colorado.gov/resource/7s5z": rows}, occupation="Nurse", location="Denver, CO")["Colorado licence register"]
        self.assertIn("1 licence in Colorado under this name. 1 of them looks like the job", got["detail"])
        self.assertIn("Registered nurse", got["results"][0]["sub"])
        self.assertEqual(self.items(occupation="Nurse", location="Denver, CO")["Colorado licence register"]["status"], "not_found")
        self.assertNotIn("Texas licence register", self.items(occupation="Doctor", location="Houston, TX"))   # it has no health workers
        self.assertNotIn("Washington licence register", self.items(occupation="Plumber", location="Seattle, WA"))   # and this one nothing else

    def test_registers_are_only_asked_about_jobs_that_need_a_licence(self):
        for job, place, want in (("software engineer", "Denver, CO", False), ("civil engineer", "Denver, CO", True), ("petroleum engineer", "Houston, TX", False), ("electrician", "Houston, TX", True), ("realtor", "Chicago, IL", True),
                                 ("lawyer", "Chicago, IL", False), ("teacher", "Hartford, CT", False)):
            self.assertEqual(any("licence register" in t for t in self.items(occupation=job, location=place)), want, job)

    def test_lawyers_and_scholars(self):
        ny = self.items(occupation="lawyer", location="New York, NY")["New York lawyers"]
        self.assertEqual((ny["status"], ny["level"]), ("not_found", "warn"))
        self.assertNotIn("New York lawyers", self.items(occupation="lawyer", location="Houston, TX"))
        rows = page({"results": [{"display_name": "Mark Webb", "works_count": 41, "id": "https://openalex.org/A1", "last_known_institutions": [{"display_name": "Leeds"}]}, {"display_name": "Anna Webb", "works_count": 3}]})
        got = self.items({"https://api.openalex.org/": rows}, occupation="professor", location="Leeds, UK")["Published research (OpenAlex)"]
        self.assertEqual([r["sub"] for r in got["results"]], ["41 publications · Leeds"])

    def test_the_employer_exists_or_not(self):
        rows = page({"data": [{"attributes": {"entity": {"legalName": {"name": "GULF DEEPWATER SERVICES LTD"}, "legalAddress": {"country": "GB"}, "creationDate": "2001-02-03"}}},
                              {"attributes": {"entity": {"legalName": {"name": "Deepwater Gulf"}}}}]})
        got = self.items({"https://api.gleif.org/": rows}, employer="Gulf Deepwater Services")["Their employer"]
        self.assertEqual((len(got["results"]), got["results"][0]["sub"]), (1, "international company register · United Kingdom · since 2001"))
        self.assertIn("doesn't mean they work there", got["detail"])
        self.assertEqual(self.items(employer="Gulf Deepwater Services")["Their employer"]["status"], "not_found")

    def test_web_search_only_with_a_key(self):
        found = {"https://api.search.brave.com/": page({"web": {"results": [{"title": "Scam <b>report</b>", "url": "https://forum.example/1", "description": "He called me"}, {"title": "x", "url": "javascript:alert(1)"}]}})}
        self.assertFalse(any(t.startswith("On the web") for t in self.items(phone="+1 415 555 0132")))
        got = self.items(found, {"BRAVE_KEY": "k"}, phone="+1 415 555 0132", usernames=["markw"])
        self.assertEqual(sorted(t for t in got if t.startswith("On the web")), ["On the web: @markw", "On the web: their phone number"])
        self.assertEqual([(r["label"], r["url"]) for r in got["On the web: @markw"]["results"]], [("Scam report", "https://forum.example/1")])


def person(platform, handle, **more):
    return dict({"platform": platform, "handle": handle, "url": {"X": "https://x.com/", "Instagram": "https://instagram.com/", "Steam": "https://steamcommunity.com/id/", "GitHub": "https://github.com/"}[platform] + handle,
                 "name": "", "bio": "", "country": "", "created": "", "links": [], "proven": []}, **more)


class Connections(unittest.TestCase):
    def join(self, *people, images=(), **case):
        return correlate.connect(dict({"usernames": ["bob"]}, **case), {"profiles": list(people)}, list(images), dashboard.same_picture)

    def test_reading_links_and_words(self):
        for link, want in {"https://www.instagram.com/Bob.B/?hl=en": ("Instagram", "bob.b"), "x.com/bob/status/5": ("X", "bob"), "https://instagram.com/p/Cxyz/": None, "https://m.facebook.com/profile.php?id=5": None, "https://webb.example/a": ("web", "webb.example"),
                           "https://docs.google.com/x": None, "https://bit.ly/3xyz": None, "javascript:alert(1)": None, "http://[bad": None, "https://cash.app/$bob": ("Cash App", "bob"), "https://t.me/bob": ("Telegram", "bob")}.items():
            self.assertEqual(correlate.account(link), want, link)
        for bio, want in {"IG: bob_b": {("Instagram", "bob_b")}, "snap - bob.b, tg @bobbie": {("Snapchat", "bob.b"), ("Telegram", "bobbie")}, "My insta is cool": set(), "insta: https://instagram.com/bob": {("Instagram", "bob")},
                          "I love snapchat stories": set(), "call 555": set(), "ps: https://webb.example.": {("web", "webb.example")}}.items():
            self.assertEqual(set(correlate.mentions({"bio": bio})), want, bio)

    def test_the_same_username_alone_joins_nothing(self):
        self.assertEqual(self.join(person("X", "bob"), person("Steam", "bob"), person("GitHub", "bob"))["groups"], [])

    def test_what_joins_accounts(self):
        bio = "Climber, dad of two and terrible cook"
        for a, b, why in ((dict(links=["https://steamcommunity.com/id/bob"]), {}, "links to"), (dict(links=["https://steamcommunity.com/id/bob"]), dict(links=["https://x.com/bob"]), "link to each other"),
                          (dict(links=["https://webb.example"]), dict(bio="me: https://webb.example"), "both link to webb.example"), (dict(bio=bio), dict(bio=bio.upper() + "!"), "in the same words"),
                          (dict(name="Bob Tate"), dict(name="Bob Tate"), "X @bob and Steam @bob use the name Bob Tate")):
            got = self.join(person("X", "bob", **a), person("Steam", "bob", **b), person("GitHub", "bob"))["groups"]
            self.assertEqual(len(got), 1, why)
            self.assertEqual([x["label"] for x in got[0]["accounts"]], ["X @bob", "Steam @bob"])
            self.assertIn(why, got[0]["why"][0])
            self.assertFalse(got[0]["photo"])
        for a, b in ((dict(name="Bob"), dict(name="Bob")), (dict(name="Bob T."), dict(name="Bob T")), (dict(name="Tate Tate"), dict(name="Bob Tate")), (dict(name="Bob Tate"), dict(name="Bob James")), (dict(name="Bob Tate"), dict(name="Bob Marsh")), (dict(bio="Hiker"), dict(bio="Hiker"))):   # too common to mean anything
            self.assertEqual(self.join(person("X", "bob", **a), person("Steam", "bob", **b))["groups"], [])

    def test_a_photo_ties_the_group_to_the_person(self):
        h = "0f" * 32
        images = [{"file": "found-x-bob.jpg", "origin": "found", "dhash": h, "sha256": "1"}, {"file": "found-steam-bob.jpg", "origin": "found", "dhash": h, "sha256": "2"}, {"file": "sent.jpg", "origin": "provided", "dhash": h, "sha256": "3"}]
        got = self.join(person("X", "bob", image="found-x-bob.jpg", created="2015-01-01"), person("Steam", "bob", image="found-steam-bob.jpg", created="2012-01-01"), images=images)
        self.assertTrue(got["groups"][0]["photo"])
        self.assertEqual(got["groups"][0]["since"], "2012-01-01")
        self.assertIn("counts in their favour", text_of(got))
        got = self.join(person("X", "bob", image="found-x-bob.jpg", created="2015-01-01", name="Peter Lind"), images=images, name="Bob Tate")
        self.assertEqual(levels(got), ["warn"])
        self.assertIn("goes by Peter Lind and has existed since 2015", text_of(got))

    def test_leads(self):
        got = self.join(person("X", "bob", bio="snap: bobby.t  bob@mail.example  +44 7700 900123", proven=["https://instagram.com/bob_tate"]), person("Steam", "bob", bio="snap: bobby.t"), phone="+447700900123")["leads"]
        self.assertEqual([(x["kind"], x["value"], len(x["from"]), x["sure"]) for x in got], [("email", "bob@mail.example", 1, False), ("username", "bobby.t", 2, False), ("username", "bob_tate", 1, True)])

    def test_all_accounts_new(self):
        new = (datetime.now() - timedelta(days=40)).date().isoformat()
        many = [person(s, "bob", created=new) for s in ("X", "Steam", "GitHub")]
        self.assertIn("All 3 accounts", text_of(self.join(*many)))
        self.assertEqual(self.join(*many[:2])["signals"], [])
        self.assertEqual(self.join(*many, person("Instagram", "bob", created="2014-01-01"))["signals"], [])

    def test_between_cases(self):
        blank = dict(images=[], phone="", email="", reply_to="", wallets=[], ibans=[], domains=[], short_links=[], documents=[], ids=[], origin_ip="", scripts=[], usernames=[], names=[], found_names=[], employer="", profile_url="")
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "results"))
            ready = dashboard.build_index({"id": "a"}, [], None, dashboard.build_accounts(os.path.join(d, "results"), {}))
        base = {**blank, **ready}
        a, b = dict(base, seen=["+447700900123"], linked=["Instagram:bob_tate"], registered=["2026-10-01 Cheap Names|one.example"]), dict(base, phone="+447700900123", linked=["Instagram:bob_tate"], registered=["2026-10-01 Cheap Names|two.example"])
        self.assertEqual(sorted((m["kind"], m["strength"]) for m in dashboard.compare_index(a, b)), [("account", "medium"), ("link", "medium"), ("phone", "strong")])
        self.assertEqual(dashboard.compare_index(base, dict(base)), [])
        self.assertEqual(dashboard.compare_index(dict(base, registered=a["registered"]), dict(base, registered=a["registered"])), [])


class SecondScan(unittest.TestCase):
    SITE = {"name": "S", "e_code": 200, "e_string": "profile-of", "m_code": 200, "m_string": "nobody here"}

    def test_both_the_code_and_the_words_have_to_fit(self):
        for status, text, want in ((200, "profile-of bob", "Claimed"), (200, "nobody here", "Available"), (200, "Prove you're human", "Unknown"), (403, "profile-of bob", "Unknown"), (200, "profile-of nobody here", "Available"), (404, "", "Unknown")):
            self.assertEqual(whatsmyname.verdict(self.SITE, status, text), want, (status, text))
        self.assertEqual(whatsmyname.verdict({"e_code": 200, "e_string": "x", "m_code": 404, "m_string": ""}, 404, ""), "Available")
        self.assertEqual(whatsmyname.verdict({"e_code": 200, "e_string": "x", "m_code": 200, "m_string": ""}, 200, "y"), "Unknown")

    def test_a_whole_scan(self):
        class Fake(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"profile-of bob" if self.path == "/yes/bob" else b"nobody here" if self.path.startswith("/no/") else b"busy"
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        at = f"http://127.0.0.1:{server.server_port}/"
        site = lambda name, uri, **more: dict(self.SITE, name=name, uri_check=uri, cat="social", **more)   # noqa: E731
        sites = [site("Yes", at + "yes/{account}"), site("No", at + "no/{account}"), site("Busy", at + "busy/{account}"), site("Adult", at + "yes/{account}") | {"cat": "xx NSFW xx"}, site("File", "file:///etc/passwd?{account}"),
                 site("Raw", at + "api/{account}"), site("Down", "http://127.0.0.1:1/{account}")]
        with tempfile.TemporaryDirectory() as d, mock_net({"list:wmn-data.json": {"sites": sites}}), mock.patch.object(sys, "argv", ["", "bob", os.path.join(d, "whatsmyname")]), mock.patch("sys.stdout", io.StringIO()) as said, \
                mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"}):
            os.makedirs(os.path.join(d, "whatsmyname"))
            whatsmyname.main()
            with open(os.path.join(d, "whatsmyname", "bob.csv"), newline="") as f:
                self.assertEqual({r["name"]: r["exists"] for r in csv.DictReader(f)}, {"Yes": "Claimed", "No": "Available", "Busy": "Unknown", "Down": "Unknown"})
            self.assertIn("1 found, 2 of 4", said.getvalue())
            acc = dashboard.build_accounts(d, {"usernames": ["bob"]})
            self.assertEqual([(r["site"], r["sources"]) for r in acc["rows"]], [("Yes", ["WhatsMyName"])])
            self.assertEqual(acc["coverage"]["whatsmyname"], {"answered": 2, "total": 4})


@unittest.skipUnless(Image, "needs Pillow")
class PhotoLookups(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for sub in ("images", "results"):
            os.makedirs(os.path.join(self.dir, sub))
        with open(os.path.join(self.dir, "case.json"), "w") as f:
            json.dump({"id": "x", "title": "x", "usernames": ["bob"]}, f)
        im = Image.effect_noise((900, 700), 60).convert("RGB")
        exif = Image.Exif()
        exif[0x010F] = "SecretCam"
        im.save(os.path.join(self.dir, "images", "a.jpg"), exif=exif)
        im.save(os.path.join(self.dir, "images", "found-x-bob.jpg"))
        self.sent = []

    def exif(self, gps):
        with open(os.path.join(self.dir, "results", "exif.json"), "w") as f:
            json.dump([{"SourceFile": "a.jpg", "GPSPosition": gps}], f)

    def run_it(self, *flags, answer=None, routes=None, key="k"):
        def opened(req, timeout, **kw):
            self.sent.append(req)
            return json.dumps(answer or {"responses": [{}]}).encode(), 200 if answer is None or "responses" in answer else 400, {}
        with mock_net(routes), mock.patch.object(enrich, "_open", opened), mock.patch.object(sys, "argv", ["", self.dir, *flags]), mock.patch.dict(os.environ, {"GOOGLE_VISION_KEY": key}), mock.patch("sys.stdout", io.StringIO()):
            photos.main()
        path = os.path.join(self.dir, "results", "photos.json")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f)

    def picture(self):
        return next(im for im in dashboard.build_images(self.dir, {"usernames": ["bob"], "location": "Houston, TX"})[0] if im["file"] == "a.jpg")

    def test_nothing_is_sent_unless_asked(self):
        self.assertIsNone(self.run_it())
        self.assertEqual(self.sent, [])

    def test_the_town_and_only_a_rough_position(self):
        asked = []
        self.exif("55 deg 36' 20.00\" N, 13 deg 0' 13.00\" E")
        with mock.patch.object(sources, "got", lambda url, **k: asked.append(url) or {"address": {"city": "Malmo", "country": "Sweden", "country_code": "se"}}):
            self.run_it()
            self.run_it()
        self.assertEqual(len(asked), 1)   # kept, so asked once
        self.assertIn("lat=55.61&lon=13.00", asked[0])
        self.assertIn("taken: Malmo, Sweden (55.6056, 13.0036)", text_of({"signals": self.picture()["flags"]}))
        self.exif("")
        self.assertEqual(self.run_it()["towns"], {})   # the photo is gone, so its town goes too

    def test_image_search(self):
        pages = [{"url": "https://www.shutterstock.com/1", "pageTitle": "Smiling <b>man</b>", "fullMatchingImages": [{"url": "x"}]}, {"url": "https://x.com/bob", "fullMatchingImages": [{"url": "x"}]}, {"url": "javascript:alert(1)"}]
        got = self.run_it("--image-search", answer={"responses": [{"webDetection": {"pagesWithMatchingImages": pages, "bestGuessLabels": [{"label": "man smiling"}]}}]})
        self.assertEqual(len(self.sent), 1)   # not the profile picture
        self.assertNotIn("key=", self.sent[0].full_url)
        copy = base64.b64decode(json.loads(self.sent[0].data)["requests"][0]["image"]["content"])
        self.assertNotIn(b"SecretCam", copy)
        self.assertEqual([p["title"] for p in next(iter(got["web"].values()))["pages"]], ["Smiling man", ""])
        flag = next(f for f in self.picture()["flags"] if f.get("tag") == "stock")
        self.assertEqual(flag["level"], "bad")
        self.run_it("--image-search")
        self.assertEqual(len(self.sent), 1)   # never sent twice
        self.run_it("--image-search", "--refresh")
        self.assertEqual(len(self.sent), 2)

    def test_one_profile_picture_on_two_sites_is_shown_once(self):
        with open(os.path.join(self.dir, "images", "found-x-bob.jpg"), "rb") as f, open(os.path.join(self.dir, "images", "found-steam-bob.jpg"), "wb") as g:
            g.write(f.read())
        got = {im["file"]: (im.get("same_as"), im.get("also")) for im in dashboard.build_images(self.dir, {"usernames": ["bob"]})[0]}
        self.assertEqual(got, {"a.jpg": (None, None), "found-steam-bob.jpg": (None, ["found-x-bob.jpg"]), "found-x-bob.jpg": ("found-steam-bob.jpg", None)})

    def test_what_the_pages_mean(self):
        case = {"usernames": ["bob"]}
        for pages, want in (([], ("info", None)), ([{"url": "https://x.com/bob", "whole": True}], ("info", None)), ([{"url": "https://news.example/1", "whole": True}], ("warn", "elsewhere")), ([{"url": "https://news.example/1", "whole": False}], ("info", None))):
            f = dashboard.web_flag({"pages": pages}, case)
            self.assertEqual((f["level"], f.get("tag")), want)

    def test_a_refused_key_is_said_and_shown_as_not_checked(self):
        got = self.run_it("--image-search", answer={"error": {"code": 400, "message": "API key not valid. Please pass a valid API key."}})
        self.assertEqual((got["web"], got["checks"][0]["status"]), ({}, "error"))
        self.assertIn("API key not valid", got["checks"][0]["detail"])
        self.assertEqual(self.run_it("--image-search", "--offline")["checks"][0]["status"], "skipped")


class Report(unittest.TestCase):
    def test_every_lookup_has_a_name_in_the_problem_report(self):
        """Otherwise a failing source would show up as "other lookup" and nobody could tell which one it was."""
        with tempfile.TemporaryDirectory() as d, mock_net(), mock.patch.dict(os.environ, {"BRAVE_KEY": "k", "IPQS_KEY": "k", "VT_API_KEY": "k", "CHAINABUSE_KEY": "k"}):
            os.makedirs(os.path.join(d, "images"))
            case = {"name": "Mark Webb", "usernames": ["markw"], "email": "mark@proton.me", "phone": "+14155550132", "region": "US", "links": ["https://shop.example"], "employer": "Acme Widgets",
                    "wallets": ["0x742d35Cc6634C0532925a3b844Bc454e4438f44e", "TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "EQCD39VS5jcptHL8vMjEXrzGaRcCVYto7HUn4bpAOg8xqB2N"]}
            case["wallets"] += ["GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN", "addr1vpu5vlrf4xkxv2qpwngf6cjhtw542ayty80v8dyr49rf5eg0yu80w", "DH5yaieqoZN36fDVciNyRueRGvGLR3mr7L"]
            case["wallets"].append("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM")
            enrich.iban_checks(case, {"ifscs": ["SBIN0000001"], "routings": ["061120000"], "swifts": ["DEUTDEFF500"], "sortcodes": ["04-00-04"]})
            enrich.story_checks(dict(case, occupation="engineer", location="Houston, TX", records=True), ships=[{"value": "Ever Given", "n": 1}])
            enrich.email_checks(case, d), enrich.phone_checks(case), enrich.profile_checks(case, d), enrich.link_checks(case), enrich.wallet_checks(case), enrich.wayback_checks(dict(case, profile_url="https://x.com/markw"), [])
            for job, place in (("doctor", "Denver, CO"), ("lawyer", "New York, NY"), ("stock broker", "Miami, FL"), ("professor", "Leeds, UK")):
                enrich.story_checks(dict(case, occupation=job, location=place))
            names = {c["name"] for c in enrich.CHECKS} | {"Photo places 1", "Image search a.jpg"}
        self.assertEqual({n for n in names if problem_report.service(n) == "other lookup"}, set())
        self.assertGreater(len({problem_report.service(n) for n in names}), 50)


class Pictures(unittest.TestCase):
    def test_pictures_of_a_removed_username_go(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "images"))
            names = ["found-steam-bob.jpg", "found-chesscom-bob.jpg", "found-steam-eve.jpg", "found-x-bobby.jpg", "sent.jpg", "found-tiktok-" + "a" * 47 + ".jpg"]
            os.makedirs(os.path.join(d, "results"))
            with open(os.path.join(d, "results", ".found.json"), "w") as f:
                json.dump([n for n in names if n != "sent.jpg"], f)
            for n in names:
                open(os.path.join(d, "images", n), "w").close()
            enrich.drop_old_pictures(d, {"usernames": ["bob", "a" * 60]})
            self.assertEqual(sorted(os.listdir(os.path.join(d, "images"))), sorted(["found-steam-bob.jpg", "found-chesscom-bob.jpg", "sent.jpg", names[-1]]))


class Kept(unittest.TestCase):
    def test_the_script_knows_the_third_scan(self):
        with open(os.path.join(os.path.dirname(HERE), "catfish-check.sh"), encoding="utf-8") as f:
            text = f.read()
        for word in ("run_whatsmyname()", "scan_handles whatsmyname", "for z in sherlock whatsmyname maigret", "--image-search) image_search=1"):
            self.assertIn(word, text)
        self.assertEqual(subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "whatsmyname.py")], capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
