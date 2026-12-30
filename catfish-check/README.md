# catfish-check

A free, local take on the useful parts of Social Catfish for WSL (or any Debian/Ubuntu Linux).
You give it what you know about a dating profile, and it runs the public checks and builds a
one-page HTML dashboard with a red-flag score. An overview page lists every case you've checked
and flags any that share photos, phone numbers, emails or usernames.

![All cases overview](screenshots/overview.png)

[SOURCES.md](SOURCES.md) lists every place it looks, what each one is told, and the ones that were tried and left out.
[ASK_FOR_SOURCES.md](ASK_FOR_SOURCES.md) is the same list as a prompt you can give another AI to find more.

It only looks at public information. It doesn't log in anywhere, scrape behind logins, or
contact the person. Use it on profiles that are talking to you, not to track people down.

## What it does

| Check | How | Cost |
|---|---|---|
| Claim by claim | Everything they told you (name, age, place, time zone, work, photos, phone, email, family) with each finding that fits it and each one that doesn't. A claim is only called contradicted when independent sources say so, and what somebody typed in on their own profile never counts as proof | Free, offline |
| Username footprint | Sherlock, WhatsMyName and Maigret, several handles per case, optional spelling variants | Free |
| Profile details | Age, name, place, bio and picture from 72 sites, such as X, TikTok, Threads, YouTube, Pinterest, Flickr, Tumblr, Steam, Freelancer, Strava, Audiomack, Myspace, OpenStreetMap, AllMyLinks, PayPal.Me and Telegram | Free |
| Dating profiles | Age, photo, job, place and start date from the public pages of Tinder, InterPals and DateInAsia, compared with what they told you. Twelve dating sites are searched for the username | Free |
| Every name that came up | One table of all names from the chat, accounts, WhatsApp, email, papers and the phone, each compared with the one they gave you. Short forms (Mike), other spellings (Kathryn, Mohammed, O'Brien), swapped order and other alphabets count as the same name, one wrong letter as an open question, a new surname as a possible marriage | Free, offline |
| Earlier names | What accounts on X, Bluesky, Steam and osu! were called before | Free |
| What changed | A new name, age or place on their accounts since your last check, and accounts that are gone | Free |
| Known scam accounts, addresses and letters | Every username, email address, number and message, compared with 9,600 Facebook and 1,000 Instagram accounts, 7,400 email addresses, 6,500 phone numbers and 34,000 pieces of letters that scammers sent, from Scamhaters United, and with 96,000 pieces of letters from before 2008. A photo, a number and a letter that lead to one and the same post are shown together | Free, offline |
| How it all connects | Works out which accounts belong together and why, and lists new usernames, emails, numbers and sites they lead to | Free, offline |
| Posting hours | Which time zone an account seems to live in, from the hours it posts (Bluesky, Mastodon, Lichess, Chess.com, GitHub) | Free |
| Photo metadata | ExifTool (camera, dates, GPS, editing software) | Free |
| Where a photo file came from | Names and marks left by Facebook, stock sites, AI tools, screenshots; phones that didn't exist yet; the camera's time zone and owner; the day a picture was put on X; many different cameras | Free, offline |
| Photos scammers use | Every photo is compared with 66,898 pictures from fake profiles that Scamhaters United has published since 2016. It finds the same picture, also made smaller, saved again or mirrored, and never another picture of the person | Free, offline |
| Writing in photos | QR codes, watermarks, @usernames, links and numbers in the pictures (Tesseract, ZBar) | Free, offline |
| Faces | Whether their photos show one person, and whether a profile picture shows the same one, with `--faces`. Nobody is looked up by their face | Free, offline, opt-in |
| AI-generated photos | IPTC/C2PA markers, generator names, Stable Diffusion settings, StyleGAN sizes; optional local detector model | Free |
| Mirrored copies | Flipped version of every photo, since scammers mirror stolen pictures | Free |
| Reverse image search | Google Lens, Bing, Yandex, TinEye buttons per photo | Free, one click each |
| Automatic image search | Web pages that use their photos, with `--image-search` | Opt-in, Google key, 1,000 photos a month free |
| Photo places | The town a photo was taken in, when the file says | Free |
| Phone | Validity, type, region, which company the number block belongs to, in the US, Britain and offline for most other countries, so app numbers show, the name and picture of a WhatsApp Business account, FTC and FCC complaints, RoboKiller and Should I Answer, SpamCalls.net for other countries, public throwaway numbers, anonymous numbers sold by Telegram, numbers that only exist in films. With `--twilio`: real line type (VoIP), carrier, caller name | Free / ~$0.02 |
| Email services | Holehe, password-reset modules disabled | Free, opt-in |
| Cross-case matching | Same photo (even resized, re-saved or mirrored), phone, email, handle, profile URL, wallet, bank account, name on the account, Cash App name, parcel number, ship or link | Free |
| Evidence | SHA-256 of every image and result file | Free |
| Their job | NPI Registry (doctors, nurses), FINRA BrokerCheck (brokers), ORCID and OpenAlex (academics), New York lawyers, licence registers of six states, and of nurses, doctors, insurance and real-estate agents, contractors, accountants, hairdressers, notaries, crane operators, electricians, inspectors, appraisers, guides and jockeys in Texas, New York, Colorado, Washington, Oregon, Delaware and Vermont, and professional engineers in Texas; links for military, pilots, lawyers, engineers, companies, ships | Free |
| Their employer | Company registers of New York, Texas, Colorado, Connecticut, Oregon, the UK, Australia, Singapore, Estonia, Norway, Finland, Czechia and France, the international one (GLEIF), firms in their own name in New York, Texas, Colorado and Oregon, New York's model agencies, and the US registers of charities and of hospitals | Free |
| Court and prison records | US federal prisons, Texas state prisons, and Justice Department cases about romance scams, under their name, with `--records`. Leads only, never a red flag | Free, opt-in |
| Flights and ships they named | Where that flight number really goes, and whether a ship of that name exists and what kind it is | Free |
| Links they send | Short-link expansion, IP-logger detection, domain age, hosting country, urlscan.io, regulator scam lists (DFPI, CFTC, SEC), official lists of the EU, Poland, Singapore, Hong Kong, Switzerland, France, Belgium, Malaysia, Taiwan, Turkey, Lithuania, Russia and the UK, 332,000 sites the FBI tied to investment scams, a picture of the site made by somebody else, Sucuri SiteCheck (blacklists, sites that are switched off or built with a ready-made profit-scheme kit), fake banks and couriers (Artists Against 419), real US banks (FDIC), thirteen volunteer scam lists, copies of the same site, the safety filters of Cisco, Control D, Cloudflare, Norton and SURBL, Google's safety page, how well known the site is, names that imitate a brand, whether a trading site is a known exchange or a licensed crypto firm, first security certificate, the day a linked post was made. The link is never opened | Free |
| Invite and app links | What is behind Discord, Telegram, WhatsApp, Viber, KakaoTalk and LINE invites, App Store and Google Play apps, TestFlight, PayPal.Me and Monzo links, who runs a GoFundMe campaign, the place on a map link, and payment pages that only pay out in some countries | Free |
| Crypto wallets | Where the money went next and which exchange can name the owner, wallets frozen by Tether or Circle, activity on Ethereum, BNB Chain, Tron, Bitcoin and seven others, fake dollars and coins that can be bought but not sold, total received, collection-wallet pattern, US sanctions list, wallets seized by Israel or named by the FBI, ransom wallets, scam-wallet lists, GoPlus, names and accounts tied to it | Free |
| Bank accounts | The bank behind an IBAN, US routing number, SWIFT code, UK sort code, Indian bank code or card number, also when it is only written in the chat, whether the account is in somebody else's name, whether it is one that opens accounts online in minutes, and whether victims already reported the account to Taiwan's police or it is on Australia's warning list | Free |
| Their name | How many Americans share it, and whether someone well known has it | Free |
| An address they gave | Whether it exists, and whether it is a home, a hotel or a parcel depot | Free |
| Reports | Posts on r/Scams, Scamhaters United (fake profiles and stolen photos since 2016) and public Telegram groups that mention their number, email, username or wallet | Free |
| Documents | Author, software and edit history of PDFs and images they send, the words of papers that only exist in scams ("fund release order"), an office with a free email address, and the links in them | Free, offline |
| Passports / IDs | Check digits of the machine-readable lines, name and expiry | Free, offline |
| Videos | Frames extracted and treated as photos | Free, offline |
| Email extras | How long it has been in known data leaks, code published with it, Gravatar name, photo and accounts, throwaway providers, domain age, mail servers, whether an Outlook or Hotmail address exists, which university it belongs to, Proton creation date, StopForumSpam | Free |
| Email headers | Real sending server, IP location, Tor, VPN and hosting addresses, spoofing checks, sender's clock | Free |
| Chat export or screenshots | Requests for money or login codes, also when they are spread over several messages, blackmail, wanting to get into your phone, wanting your papers, passing on money or parcels, easy-money tasks, offers to get lost money back, promises of an inheritance, a prize or a box, pressure with feelings, letters worded like those of scammers, whether the chat goes step by step like a romance scam, active hours, "good morning"s and "it's 6 pm here" against their claimed time zone, amounts and payment services of another country, messages with template blanks or somebody else's name in them, pasted text, copied love quotes, parcel numbers that can't be real, stories that change, reused-script search | Free, offline |
| The weather, the sun, holidays and earthquakes | "It's snowing", "watching the sunset", "it's a public holiday here" and "we just had an earthquake", compared with what it was where they say they live | Free |
| Fake firms | Their numbers, email addresses and employer, also the ones in the chat and in documents, against 1,756 fake or unregistered firms on the SEC's warning list, and email addresses against 420 on the French regulator's | Free |
| If they threaten you | When a message reads like blackmail, the top of the page says what helps: not paying, how to keep pictures off the big platforms for free, and where to report it in the US and the UK | Free, offline |
| Chats in other languages | Spanish, Portuguese, French, German, Italian and Dutch: money, codes, threats, promises of a fortune, investments, moving to WhatsApp, no video, secrecy, and names, ages and places they give. For twenty other languages the page says that only the English phrases were looked for | Free, offline |
| How the chat went | One picture with the messages per day from both sides and a numbered mark wherever something began: moving to another app, no video, a second age, the first request for money. Below it the same list in order, with the quotes and what to do | Free, offline |
| Well-known tricks by name | "New number, and soon a bill to pay", "the safe account", "a bank card to give a parcel to", "vouchers for the boss" and 40 more, in seven languages, each with what to do now. Some take one sentence, others two to four parts over several days | Free, offline |
| A second reader | A small language model on your own PC reads the whole chat and says who they claim to be, what they want, and whether it takes it for a scam. Nothing leaves the PC | Free, offline, opt-in (2.5 GB) |
| Voice messages | Written down on your own PC and read like the rest of the chat, with `setup --with-voice`. The same recording in two cases, voice files made by a generator that names itself, and recordings that were passed on are pointed out | Free, offline, opt-in (850 MB) |
| Too quick to be one person | Long answers that came quicker than anyone can type, and days without a pause for sleep. It names dictation as the ordinary explanation | Free, offline |
| What their site and Telegram channel say | Read from a saved copy, so you never open the site: a fixed daily profit, a fee before you can withdraw, the wording of ready-made investment sites, "since 2009" on an address from last month, somebody else's company number, and contacts on it that are also theirs | Free |
| Reports, already written | Texts for your bank, the FBI, the police, the app, the exchange, their email company, Telegram and the company behind the site, filled in with dates, sums, wallets and quotes, and cut to what each form takes. You read them, change them and send them yourself | Free, offline |
| If you already paid | What to do in the first hours, at the top of the page. It opens by itself when you wrote that you sent money | Free, offline |
| Chat review by Claude | Tactics, contradictions, what counts in their favour, next steps | Opt-in, Anthropic API key |

Without a key, reverse image search can't be automated short of scraping Google, so each photo gets
buttons. Clicking one opens the search site and copies the photo's Windows path to your
clipboard. Paste it into the site's upload dialog. For images you pass with `--image-url`, the
buttons search that URL directly. The page doesn't load such a picture until you press "Load it anyway",
because the site it's on would see your address.

## See an example first

```bash
./catfish-check.sh demo
```

This builds three made-up cases and opens one, so you can see what you get. It needs no setup and
no internet, and it stays separate from your own cases.

## Install (WSL)

Already have it? `./catfish-check.sh update` gets the newest version, when this folder came with `git clone`. Your cases are elsewhere and stay as they are.

In an Ubuntu WSL terminal, from this folder:

```bash
chmod +x catfish-check.sh
./catfish-check.sh setup              # core tools
./catfish-check.sh setup --with-ai    # optional: also the local AI detector (~1 GB)
./catfish-check.sh setup --with-faces # optional: also the face comparison (~150 MB)
./catfish-check.sh setup --with-voice # optional: also listening to voice messages (~850 MB)
./catfish-check.sh twilio-setup       # optional: Twilio Lookup credentials
./catfish-check.sh doctor             # shows what's installed
```

Setup takes a minute or two and asks for your Linux password once. If a tool stops working later
(a Python upgrade can do that), `doctor` says which one and running `setup` again repairs it.

### Twilio Lookup (optional)

Offline analysis can't tell VoIP from mobile for US and Canadian numbers. Twilio can. Sign up at
twilio.com (trial credit covers a lot of lookups), copy the Account SID and Auth Token from the
console, and run `twilio-setup`. They're saved to `~/.config/catfish-check/twilio.env`, readable
only by you, and passed to curl via stdin so they never show in the process list. Each `--twilio`
lookup costs about $0.008 for line type plus $0.01 for caller name.

### A second reader on this PC (optional)

The word rules only find wordings that somebody thought of. A language model reads the chat as a whole, and it does so on your PC: the chat isn't sent anywhere.
It needs [Ollama](https://ollama.com), which is free, 4 GB of free memory and 2.5 GB of disk:

```bash
./catfish-check.sh reader
```

This looks for Ollama, installs and starts it if needed, fetches the model and lets it read two invented chats, so you see that it works. It asks before each download. Running it again repairs what is missing.

By hand it is `sudo apt install zstd`, `curl -fsSL https://ollama.com/install.sh | sh` and `ollama pull hf.co/Qwen/Qwen3-4B-GGUF:Q4_K_M`.

From then on every run with a chat asks it by itself, and `doctor` shows whether it is there. On four processor cores without a graphics card it took 10 to 30 seconds for a short chat and about a minute for a long one. An older PC needs longer. `--quick` leaves it out.
Of a very long chat it reads the start and the end. The page warns, as a caution and never more, only when the model is very sure. Otherwise its opinion is there to read but doesn't count.
If Ollama already runs on Windows, it only listens to Windows at first. Set `OLLAMA_HOST` to `0.0.0.0` in the Windows environment variables, restart Ollama, and it is found from WSL by itself. The firewall may ask, and other devices at home can then use it too, so a second Ollama inside WSL is the simpler way.
For Ollama on another PC at home, set `CATFISH_READER_URL`, for example `http://192.168.1.20:11434`. Addresses on the internet are refused.
Ollama itself asks ollama.com for its lists of models when it starts. Nothing about a chat is in that, and `OLLAMA_NO_CLOUD=1` turns it off, which is how `reader` starts it.

### Image and web search (optional)

- **Google Cloud Vision** finds other web pages that use their photos. Make a project at console.cloud.google.com,
  turn on the Cloud Vision API, create an API key, and set `GOOGLE_VISION_KEY`. Then add `--image-search`, or tick
  "Look for their photos on other websites" in the app. The first 1,000 photos a month are free, then $3.50 per
  1,000. The photos are sent to Google, without the location and camera details in the file. It never runs unless
  you ask, and a photo is never sent twice.
- **Brave Search** looks for pages that mention their number, email address, usernames, or name and job. Set
  `BRAVE_KEY` (api-dashboard.search.brave.com). It then runs with every check and uses up to six searches.

Both were built from the services' documentation and tested against made-up answers, not with a real key. If one
doesn't work, the page shows it as not checked, and `problem` says why.

## Use

The easiest way is the page in your browser:

```bash
./catfish-check.sh app
```

![The start page](screenshots/app.png)

Drop in photos or videos, paste the chat, press Start and watch it run. When it's done, the results open in
the same tab. Keep the terminal window open while you use it; Ctrl-C closes it.

The page is served by your own computer and nothing else can reach it. The address it prints has a
one-time key in it, so other websites and other users of the computer can't open your cases. Ticks
and notes are stored by your browser per address, so those you make here are separate from ones on
a dashboard you opened as a file.

Guided mode asks the same things in the terminal. It asks a few questions, runs the check, and shows the command it
used so you can repeat it:

```bash
./catfish-check.sh
```

Or give everything on one line. The first word is the name of the check:

```bash
./catfish-check.sh run hinge-mark \
  --username mark.w.drilling --username markw_rig99 --variants \
  --phone "+1 415 555 0132" --twilio \
  --email someone@gmail.com --email-probe \
  --name "Mark Williams" --location "Houston, TX" --platform Hinge \
  --images 'C:\Users\you\Downloads\mark-pics' --ai-model
```

Things they told you or sent you:

```bash
./catfish-check.sh run --case "hinge-mark" \
  --occupation "petroleum engineer on an oil rig" --employer "Gulf Deepwater Services" \
  --their-timezone America/Chicago \
  --chat 'C:\Users\you\Downloads\WhatsApp Chat with Mark.txt' \
  --link https://bit.ly/3xyz --wallet TQn9Y2kh... --iban "GB82 WEST 1234 5698 7654 32" \
  --document bank_letter.pdf --video clip.mp4 --email-headers message.eml \
  --mrz "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<|L898902C36UTO7408122F1204159ZE184226B<<<<<10"
```

- `--chat` takes a WhatsApp "Export chat" .txt or .zip from a phone in any of the usual date styles, messages copied from WhatsApp Web or
  Telegram, a Telegram `result.json` (of one chat or of everything) or `messages.html`, text messages from Android's SMS Backup & Restore (.xml; the case only keeps the ones with this person, so keep the backup too) or iMessages exported on a computer, an Instagram or
  Facebook `message_1.json` (from "Download your information"), or plain
  `2026-01-31 21:04 Name: text` lines. Hinge, Tinder and Bumble have no export, so copy or type the
  chat into a text file with each message starting with `Me:` or their name and a colon, or use `--chat-image`. Without
  dates it can still check the wording, but not their active hours. If it can't tell which person in the chat is them, it asks
  rather than guesses: answer with `--chat-them NAME` (or `--chat-me NAME`).
- Voice messages come along when you export a WhatsApp chat with "Include media" (a .zip) or give `--chat` the folder that Telegram for the computer
  makes. After `setup --with-voice` they're written down on this PC and quoted as "voice message". It gets names, numbers and strong accents wrong, so listen
  yourself before you rely on one. Without it they are counted, and the page says they weren't listened to.
- `--chat-image` takes screenshots of the chat, or a folder of them, oldest first. They're read on your computer: what
  starts at the left edge is theirs, what is set in is yours, and messages shown on two screenshots are counted once. Look through
  the text it made (the path is printed) and correct it, because it does misread words. Screenshots have no usable dates, so
  the checks of hours and days need an export.
- `--address` checks a street address they gave you. One they wrote in the chat is found automatically.
- `--faces` compares the faces in the photos. It keeps only how alike two pictures are, no face data. Age, sunglasses,
  filters and poor light fool it, and it makes more mistakes with some people's faces than with others.
- `--records` looks for their name in US federal prison records and in the Justice Department's announcements about romance
  scams. In the app, tick "Search court and prison records". With a free account at courtlistener.com, set `COURTLISTENER_KEY` to add
  federal court cases. A fake profile often has a borrowed name, so whoever turns up may be an innocent stranger.
- Links and wallets they wrote in the chat are found and checked automatically. Emails and phone
  numbers get a "Check it" button that copies the command to look them up.
- Their active hours are compared with where they say they live, so `--location "Houston, TX"` is enough.
  `--their-timezone` overrides it. A phone number's own zone is never taken as their word for where they are.
- `--my-timezone` is the zone of the device that exported the chat, if it isn't this computer's.
- `--llm` sends the whole conversation to the Anthropic API for a written review. It needs
  `ANTHROPIC_API_KEY` and costs a few cents for a typical chat. Nothing is sent without this flag.
- `--mrz` is the two lines of `<<<` text at the bottom of a passport photo page, typed exactly,
  separated by `|`.
- `--email-headers`: in Gmail use "Show original", in Outlook "View message source", and save it.
- `--offline` looks nothing up in these extra checks. Answers from earlier runs are used, with their date.

Optional keys, set as environment variables: `GOOGLE_VISION_KEY` and `BRAVE_KEY` (above), `IPQS_KEY` (phone and email fraud scores),
`VT_API_KEY` (VirusTotal verdict on links), `URLSCAN_KEY` (words of a site no web archive has; free account), `CHAINABUSE_KEY` (crypto scam reports), `COURTLISTENER_KEY` (federal court cases).

Everything except the name is optional. `./catfish-check.sh run --help` lists every flag by
group. Mistyped flags get a suggestion, missing files are listed at the end, and long scans show
a running timer. Windows paths work for `--images`. When it finishes, the
dashboard opens in your Windows browser. Maigret takes a few minutes per handle; add `--quick`
to skip it. `--variants` adds up to six spellings per handle (swapped `.`/`_`/`-`, dropped
trailing digits) and runs them through Sherlock only.

```bash
./catfish-check.sh compare              # rebuild everything and open the all-cases overview
./catfish-check.sh list                 # your cases
./catfish-check.sh open hinge-mark      # reopen a dashboard
./catfish-check.sh report hinge-mark    # rebuild one case (or --all)
```

Running `run` again with the same name adds to the case. New photos and handles are added, other
flags overwrite old values, and saved details are reused. A new chat or new email headers replace the old ones,
which stay in the case under `input/earlier/`. The slow username and email scans are
reused unless the handles changed (add `--refresh` to redo them; if the new scan is blocked, the earlier
one stays), so adding one photo takes seconds. Each run also cross-checks the case against all your others and refreshes any it matches.

## The case dashboard

![Case dashboard](screenshots/case.png)

![Conversation analysis](screenshots/conversation.png)

![Things that do not add up](screenshots/cross-checks.png)

![How the accounts connect](screenshots/connections.png)

![Reports, already written](screenshots/report.png)

- **What we found / What to do now**: at the top. The verdict stays "Not reviewed yet" until you
  tick the checklist. It never shows a green all-clear on its own.
- **Matches with your other cases**: shown when any evidence is shared.
- **Things that don't add up**: comparisons across sources. Two or more independent sources
  giving a different name, pointing to another country, or showing another time zone.
  Photos that carry a GPS position are compared with the country they claim: one is treated as a trip,
  several with none at home as a question to ask.
- **How it all connects**: accounts that link to each other, use the same picture, the same words or the same full
  name are put together, with the reasons. The same username alone never joins two accounts. A group that uses a photo
  they sent you is marked. Under it are new leads: other usernames, emails, numbers and sites those profiles
  point to, each with a "Check it" button.
- **What they said about themselves**: their age, family, work and home in their own words, next to each other with dates.
- **Timeline**: when accounts, sites and wallets were created against when you started talking.
- **Photos**: original and mirrored side by side, EXIF, warnings, an AI-generated check, search
  buttons, and a result picker. Marking a photo "found under a different name" ticks that item on
  the scorecard.
- **Username footprint**: every hit, which tool found it, and which handle. Chips filter by handle.
  Star the accounts that really look like the same person.
- **Email / Phone**: services the email is registered on; phone type, carrier, and the Twilio
  line type and caller name, with a warning if the caller name doesn't match the claimed name.
- **Their story**: registry results for the job they claim, plus where to check by hand.
- **Conversation**: pattern hits with quotes, a chart of the hours they're active (in their
  claimed time zone and yours), sentences to search for, and the Claude review if you asked for one.
- **Links, money & documents they sent**: one card per item with the findings.
- **Report it**: shown when there is something to report. Each text can be changed on the page, counts its letters against what the form takes,
  and has a copy button. Your changes stay in your browser. Nothing is sent for you, and what you have to add yourself stands in [brackets].
- **Quick searches**: about 100 ready-made links, including free people-search sites, court and
  offender records, face search, deepfake and AI detectors, regulator lists and where to report.
- **Tooltips**: hover, focus or tap any dotted-underlined term for a plain explanation. Copy
  buttons sit next to usernames, numbers, wallets and file fingerprints.
- **Red-flag checklist**: a weighted checklist. Items the tool detected (AI photos, VoIP, linked
  cases) show as suggestions. You tick them yourself. The score is a reason to slow down, not proof.
- **On a phone**: sections fold into rows with a count of what needs a look. Tap one to open it;
  links into a section open it for you.

  <img src="screenshots/phone.png" width="280" alt="The case page on a phone, with sections folded into rows">

- **Notes** and **Export review** (JSON).
- **Print / PDF** makes a report you can hand to a bank, the app or the police: the verdict, what you
  ticked and your notes first, then the evidence and file fingerprints. Search links and buttons stay out.

## The overview

`overview.html` in your cases folder shows every case on one page, with scores, VoIP and AI
badges, a connection map of the cases that share evidence, and a list of exactly what they share.
Scores come from each dashboard's checklist, stored in your browser. Chrome and Edge share that
storage between local files. Firefox may not, so scores can show "Not scored" there.

## How the checks work

- **Joining accounts** needs a reason you can check yourself: a link, a shared link, the same picture, the same bio
  (20 characters or more), or the same first and last name.
- **The volunteer scam lists** all have mistakes, so a site on one of them is a caution and only two or more
  count as serious. They are downloaded once a week (about 40 MB with the other lists) and searched on your computer, so nobody is told which site
  you looked up.
- **Safety filters** are free name services that refuse to open dangerous sites. In December 2026 Control D's caught 67 of 67
  live phishing sites, Cisco's 59 and Cloudflare's 46, and none of them blocked any of 240 ordinary sites. One is a caution, two are serious.
- **Copied quotes** are spotted with `quotes.txt`, which holds fingerprints of 43,000 love quotes and not the quotes themselves. The chat isn't
  sent anywhere. Tried on a million words of ordinary conversation, it was wrong once.
- **Known letters** are spotted with `scamlist.gz`, which holds fingerprints and not the letters themselves. A message counts when at least eleven
  words in a row are the same. Of the letters from 2016 to 2026, about one in ten has a piece that was already in an older one. Pieces that
  are also in the Bible, Shakespeare, poems, well-known quotes, ordinary emails or ordinary chats were taken out. Tried on 9,700 ordinary messages that weren't
  used for that, it found nothing. The letters from before 2008 are from the
  [CLAIR collection of fraud email](https://aclweb.org/aclwiki/CLAIR_collection_of_fraud_email_(Repository)) by Dragomir Radev, CC BY 3.0. The wording check learned from the same ones.
- **Small clues add up.** An amount in naira, an account at a Nigerian payment app and a Nigerian number in the chat each mean little. When three clues of
  different kinds point to one country that they never mentioned, the page says so once, as a question.
- **Card numbers, their security codes and passwords** in a chat are blanked before anything is saved, shown or sent to `--llm`. Only the digits that name
  the bank and the last four stay. Your export itself isn't changed.
- **Requests** are read in every part of a message, so "I would never ask you for money. But please send me $500" counts, and "you don't have to send me money"
  and "my sister asked me for money" don't. What is typed over two or three messages in a row is also read as one.
- **Requests are weighed.** "The plumber wants 200 euros" is only a mention and warns of nothing. "Can you lend me 40 dollars?" is a caution. A plain request for a hundred or more, or for gift cards, fees or a ticket, is serious,
  and so is asking twice. Tried on 259,600 messages of ordinary conversation, 2 were taken for a serious request for money, 2 for a scam story, 2 for an investment pitch, and none for blackmail or the promise of a fortune.
- **Real people** were tried too: 821 private chats of ten or more text messages from 219 people, most of them in Singapore and India, who gave them to a university (the NUS SMS corpus). 4 of the 821 get a serious warning
  and 30 a caution, most of them because a friend really did ask for money or a passport number.
- **Several messages together.** Few scammers write "send me $500". They write "there was an accident", "my account is on hold", "if you can manage 900" and "the accountant takes it on his own account". Each is ordinary, so `stretch.py` looks at every
  stretch of 16 messages for some 90 small signs, in what they wrote and in what you wrote ("the agent says it is 450 and he wants bitcoin", "my son thinks this is a scam"), and adds up what each of them weighs. A story that is complete within a few
  messages counts extra. Meeting each other, sharing a cost and being paid take weight off, and a chat of thousands of messages needs more than a short one. The page names the signs and quotes the messages.
  The weights are in `signs.py`, where you can read them. They were worked out once, from chats written for it and ordinary conversations. Countries, faith and names are not among the signs, and a test makes sure of that.
  Spanish, Portuguese, French, German, Italian and Dutch have their own words for the same signs, in `abroad.txt`. A message in one of those languages is read with its own list, short forms and missing accents included ("vc", "nao", "ueberweis").
- **Whole chats it had never seen.** AI writers that were not shown the program wrote 280 chats in seven languages for it. Half of them stayed closed until the program was finished, and were opened once:

  | Out of | Version before | Now |
  |---|---|---|
  | 75 scam chats: any warning | 34 | 51 |
  | 75 scam chats: a serious one | 20 | 45 |
  | 52 honest chats, nobody asks for money: any warning | 3 | 3 |
  | 52 honest chats, nobody asks for money: a serious one | 2 | 2 |
  | 13 honest chats, a friend asks for money: any warning | 9 | 9 |

  40 of the 75 follow real reports to the Better Business Bureau, and it warned of 31 of those. The signs were made with such reports at hand. Of the 35 that were made up freely it warned of 20. So expect it to miss one scam in three, or more, and take a clean page for what it is.
- **The same in six other languages.** Another 168 chats were written the same way, 28 in each of Spanish, Portuguese, French, German, Italian and Dutch. They are in `training/six`. Again half stayed closed until the end and was scored once:

  | Out of | Version before | Now |
  |---|---|---|
  | 42 scam chats: any warning | 10 | 28 |
  | 42 scam chats: a serious one | 5 | 17 |
  | 36 honest chats, nobody asks for money: any warning | 0 | 2 |
  | 36 honest chats, nobody asks for money: a serious one | 0 | 0 |
  | 6 honest chats, a friend asks for money: any warning | 0 | 4 |

  By language it warned of 6 of 7 in Portuguese and Dutch, 5 of 7 in Spanish, French and Italian, and only 1 of 7 in German. After that the German ones were read, and rules were added for the tricks in them: an "officer" who fetches the valuables, a "cancellation" to approve
  in the app, a card that is needed "to receive money", a loan that costs money first, what to tell the bank. That brings German to 5 of 7, but on chats it has now seen. How well it does on new German ones hasn't been measured.
- **Tricks by name.** `tricks.txt` has 29 tricks that show in one sentence, `plots.txt` 16 that take two to four parts over up to two weeks, both in seven languages. The page names the trick, quotes the messages and says what to do now.
  In 2.6 million ordinary lines no such sentence was found, and in 7,145 ordinary and honest chats no such plot. A message that warns of a trick doesn't count.
- **A new exam, and what it showed.** 228 more chats in seven languages were written by AI writers that were not shown the program, in two sets (`training/seven`). The first set was scored once with the tricks, then read, and the plots were built with it. The second was scored once after that:

  | Second set, out of | Version before | Word rules now | With the second reader |
  |---|---|---|---|
  | 49 scam chats: any warning | 16 | 19 | 42 |
  | 49 scam chats: a serious one | 14 | 14 | 14 |
  | 49 honest chats, nobody asks for a loan: any warning | 3 | 3 | 8 |
  | 49 honest chats, nobody asks for a loan: a serious one | 1 | 1 | 1 |
  | 7 honest chats, a friend asks for a loan: any warning | 0 | 0 | 1 |

  So 46 more tricks gave 3 more scams. On the first set the same rules now find 62 of 62, because they have seen it: word rules learn the chats they were made from and little more. Without the second reader expect the program to miss more than half of all scams that are told in new words.
- **The second reader** read both sets: it warned of 92 of 111 scams and of 14 of 96 honest chats, and of 3 of 21 where a friend asks for a loan. Its question and the point where it counts as sure were set on the older practice chats, but some of the new ones had been read by then, so take the numbers as a little flattering.
  By language it found 22 of 23 in English, 12 of 13 in Portuguese and French, 19 of 23 in German, 10 of 13 in Spanish and Italian, and 7 of 13 in Dutch. The honest ones it gets wrong are nearly all about somebody who wants to be paid: a plumber, a guesthouse, a betting pool. That is why it is only a caution.
  Together with the word rules, 23 of these 96 honest chats get at least a caution. All of them are about money, codes or papers on purpose. Of 48 everyday conversations that weren't written for it (small talk and film scenes in six languages) it warned of 2.
- **Ordinary conversations.** In 19,007 that the weights were not made from (small talk, customer service, text messages, office emails) the signs together gave 12 cautions and 2 serious warnings.
  In 7,000 in the six other languages (small talk and film scenes) the whole chat page gave 11 cautions and 2 serious warnings. Before those languages had their own words it was 8 and 2.
  A random stream of 5,000 text messages by other people got one in 1 of 8 tries. In the version before it was all 8, so long chats with people you know should be much quieter now. A scam between 2,000 ordinary messages is still found nearly as often as one by itself.
- **Wording.** Rules only find what somebody thought of. So `wording.gz` holds words and pairs of words with weights, worked out once from thousands of letters that scammers really sent and
  several hundred thousand ordinary messages and office emails. It isn't sent anywhere and doesn't change. Names, countries, peoples, faith, family, illness and mistakes in English are not in it: a test swaps the names in a message and wants the same result.
  Of 454,570 ordinary texts it had never seen, it took 12 for such a letter, and it recognised 90% of 2,531 unseen scam letters. It knows letters and not chats, so by itself it is a note, and on several days at most a caution.
- **Real scammers' chat lines** are harder. Of 82 that volunteers had posted and that no part of the program was made from, the rules and the wording check together found 56.
  So about one in three gets through, and a clean page is no proof.
- **The steps of a chat.** An opening line like scammers send, big feelings, another app, a reason not to be seen, trouble, money: each means little. When at least five different kinds come up within two months, first getting close and then a request
  for something, the page says so once, as a caution, with the day of each. In a long relationship nearly all of them come up sooner or later, so it stays quiet when the two have met.
- **Other languages** were tried on 266,000 everyday sentences, most of them from Mozilla's Common Voice collection: 70 were taken for a scam phrase, two
  thirds of those for some form of "I love you". Of 180 typical lines from scammers, written for this test, all are found, which says less than real ones would. English was recognised for all 37,756 speakers of another collection.
- **Names** were tried on 20,000 pairs of strangers with common American names: none was taken for the same person.
- **Ages** on dating profiles are only held against them when the username is unusual or the profile uses their photos.
- **One username is one source.** Fifteen accounts called @peter that give another name are one finding, not fifteen, and
  only a note, because many people share a username like that. It becomes serious when something else agrees, like the
  email or the phone.
- **Where the money went**: the last 200 dollar-coin transfers of a Tron wallet, the last 50 of an Ethereum one and the last
  25 of a Bitcoin one. When the money reached an exchange, that exchange knows who owns the account, and the police can ask it.
- **Posting hours** need 40 posts on 7 or more days. An account with no quiet hours says nothing.
- **Photo matching** uses a 256-bit difference hash of each photo and its mirror image, so
  resized, recompressed and flipped copies still match. Different photos of similar poses don't.
- **AI markers** are strong when present (an IPTC `trainedAlgorithmicMedia` tag, a generator
  name, Stable Diffusion settings in a PNG). Dating apps and social sites strip them, so "none
  found" proves nothing.
- **The detector model** (`--ai-model`, default `Organika/sdxl-detector`; set `CATFISH_AI_MODEL`
  to try another Hugging Face image classifier) is a weak signal. Detectors miss newer generators
  and sometimes flag heavily filtered real photos.

## Limits of the new checks

- **Active hours** needs about 40 of their messages and is weak evidence. Night-shift workers
  and insomniacs look "foreign" too.
- **Registry lookups are mostly US-only** and match by name. The licence registers cover Colorado, Connecticut, Delaware,
  Illinois, Texas (trades) and Washington (health workers). A common name will always find someone,
  and a missing record is only meaningful for jobs that require a license.
- **The words of a site** were tried on 176 ordinary sites and 46 real brokers, banks and exchanges without a false alarm, and on pictures of 140 investment scam
  sites, where they caught 27, about one in five. So a site without a remark isn't cleared.
- **A licence or a company number on a site** can be copied from a real firm. The page says whose it is and where to look it up.
- **Voice messages** were tried with computer voices in English and German, not with real recordings of people.
- **Court and prison records** go by name alone, so they are leads and never count as a red flag. State and county records aren't in them,
  and there is no national police record that the public can search. The page links to the state courts, VINELink and the sex offender registry.
- **Dating apps**: Tinder has a public page only for people who chose a username there. Hinge, Bumble, Match, OkCupid, Plenty of Fish,
  Facebook Dating and Nextdoor show nothing without an account, so nothing can check them for you.
- **Parcel numbers**: the last digit shows that a number was made up. A number that fits can still be somebody else's parcel.
- **Passport check digits** catch crude fakes. Scammers mostly send real passports stolen from
  other victims, which pass.
- **Regulator lists**: California's names the sites themselves, so a hit is strong. The CFTC and SEC
  lists name companies, so a site with the same name is only a hint. If a list can't be read
  properly, it is reported as not checked. No hit means little, because most scam sites are never
  listed.
- **Ethereum wallets**: the free data often leaves out their activity, so the page sends you to
  Etherscan for it.
- **Proton addresses**: Proton answers the same way for new addresses and for ones that don't exist,
  so only old ones get a date.
- **Call complaints** count people who complained about a number. Callers can fake the number shown, so its owner isn't
  always to blame.
- **The company behind a number** is the one its block was first given to. Numbers move between companies, so this is only a hint
  that a number may be an app number.
- **Weather**: only snow, or two or more days that don't fit, count. The day before and after are compared too.
- **"Copies" of a site** share its exact page title. A company with many addresses can look the same.
- **Writing in photos**: small, slanted or faint text is often missed.
- **Data leaks**: only how many and when. Which sites leaked an address can reveal private things about someone, so
  that isn't shown or kept.
- **X, Reddit, Wikipedia and Wikidata** turn away many lookups. The page then says they couldn't be checked.
- **Profile pictures found online** are saved into the case as
  `found-*` so they join reverse search and cross-case matching.

## How it avoids wrong accusations

A wrong result here can hurt an innocent person, so the tool is built to under-claim:

- Findings say what was observed, not what it proves, and name the innocent explanation.
- Names only "mismatch" when both sides are real personal names and the surname differs by more than one letter.
  Sharing a first name is not a match; a caller ID of "WIRELESS CALLER" is not a name.
- An account on the list of Scamhaters United is a reason to read the post, not a verdict: now and then a post links the
  real page of the person whose photos were stolen. The same goes for a photo and an account that are in one post.
- A shop, a service or a team in a sender's name ("Lily Boutique", "Google Calendar") is no person, and talk about a payment app is no request to pay with it.
- Names in Cyrillic or Greek are matched with their Latin spelling, but only ever to say they agree.
  Spellings vary too much to call a difference a mismatch.
- Registry lookups run only where they apply (the US medical registry for US locations, the
  broker registry only for broker claims), and "no record" is worded as "no match under this
  spelling".
- Photos match across cases only when they are nearly identical; near-blank images never match.
- Big sites (Instagram, PayPal...) and unexpanded short links never link two cases.
- The scam lists were run against the 100,000 most-visited sites in December 2026. Regulators list single
  pages on a few of them, like Bluehost and Douyin, so a warning about a site that big is only a caution. Two or more volunteer lists agreed on one, a site known for malware. A page on a site anyone can post to, like Etsy or Zendesk,
  never counts against the site itself.
- Some sites say yes to any username. About once a week the tool also searches for a nonsense one, and
  leaves out every site that claims to have it. They're listed under the results.
- A site that refuses to answer ("forbidden", "too many requests") counts as not checked, never as an
  account found or missing. The email search is held to the same rule: 24 of its 117 site checks say
  "no account" whatever happens, so their "no" isn't counted.
- Any name, number or account the checks turn up may belong to an unrelated person or a victim
  of the same scammer. The dashboard says so wherever one appears, and lookups about real people
  sit in a collapsed section with a warning.

## Tests

```bash
python3 -m unittest discover -s tests
```

816 tests cover the offline logic directly, every online service through canned responses in
`tests/mock_services.py`, how accounts are joined, and regression cases for false positives (innocent chat messages,
accented names, foreign phone numbers, common job titles). `tests/test_whole.py` runs the whole program on a made-up scammer
with 44 planted clues, which all have to reach the page, and on six honest people, who have to come out clean. They don't prove the live services still answer in that format.

## Files

```
~/catfish-cases/
  overview.html          all cases
  <case>/
    case.json            what you entered
    dashboard.html       open this
    images/              copies of the photos (+ flipped/)
    documents/           documents they sent
    input/               chat export and email headers (replaced ones in earlier/)
    results/             raw tool output, enrich.json, chat.json, runlog.jsonl, index.json,
                         imgcache.json (so rebuilds don't re-read every photo),
                         answers/ (what each online lookup said last),
                         photos.json (places and pages found for the photos)
    evidence/sha256.txt  hashes of everything above
```

Set `CATFISH_HOME` to keep cases elsewhere. Case folders are created with `chmod 700`.

## Do the sources still tell the truth?

```bash
./catfish-check.sh check-sources
```

Sites change their pages without telling anyone. This asks 131 sources something with a known answer, such as an old and
well-known account, and a name nobody has. It takes about a minute, uses nothing from your cases, and lists the ones
that are silent or wrong. In December 2026, 121 of 127 were right, 6 gave no answer and none was wrong.

The chat rules were tried on 17,878 ordinary conversations between strangers (the PersonaChat collection). Two of them got
a red warning.

## When a check is blocked

Sites often block or rate-limit these tools. A blocked check says nothing either way, so the
dashboard keeps "couldn't be checked" apart from "nothing found": it shows how many sites
answered, lists every unanswered check at the top under "What couldn't be checked", and never
shows an all-clear while there are gaps. Blocked scans aren't reused; they run again next time.

Every answer an online lookup gives is kept in the case. If a site refuses or can't be reached on a later run, its
last answer is used and the page says which ones and from when, so a bad day doesn't erase what you already found.

## If something looks wrong

```bash
./catfish-check.sh problem hinge-mark
```

This prints which checks worked and why others failed, to paste when you ask for help. It holds no
names, usernames, links, messages or file names. The page from `app` offers the same report when a
check finishes.

## Fixing a mistake

```bash
./catfish-check.sh run hinge-mark --remove wrong_handle     # also works for a link, wallet, phone, email...
```

This takes the value and its scan results out of the case. To drop a photo, delete it from the
case's `images` folder and run `./catfish-check.sh report hinge-mark`.

## Privacy and deleting a case

Cases stay on your computer, readable only by your user account, but they are not encrypted.
They can hold chats, photos and passport details, so delete them when you're done:

```bash
./catfish-check.sh delete hinge-mark     # asks you to type the name first
```

What leaves your computer: names, usernames, jobs, employers, emails, phone numbers, links and wallet addresses go to the services
in [SOURCES.md](SOURCES.md). For a photo with a location in it, the position goes to OpenStreetMap, rounded to
about a kilometre. For weather they described, the town they gave and the dates go to Open-Meteo, and to the US Geological Survey when they wrote about an earthquake. Sites they sent are opened by Sucuri's scanner, not by you. Flight numbers go to ADSBdb. An address they gave goes to the US Census
Bureau and OpenStreetMap. The second reader runs on this PC and sends nothing out. The photos, chat and documents themselves stay here unless you use `--image-search` (photos to
Google) or `--llm` (chat to Anthropic). Voice messages are written down on this PC.

Ticks and notes live in your browser, not in the case. Use "Erase my ticks and notes" on the
page before deleting.

## Tool versions

`setup` installs the exact versions the parsers were checked against (listed near the top of
`catfish-check.sh` and in `requirements.txt`). Change them on purpose, then rerun the tests.

## Limits

- No free tool finds a real name, address or relatives from a username or number. That data is
  what paid people-search sites sell. Twilio's caller name is the closest thing, and it's often
  empty for prepaid and VoIP numbers.
- Username matches are only leads. Many people share handles.
- Most apps strip EXIF and AI markers, so missing metadata is normal.
- A live video call is still the best single test, though nothing here can tell a faked one. The page lists what to ask for during the call.

## Known gaps

The biggest first:

1. Without the second reader, 30 of the last 49 scam chats it had never seen got no warning, see "A new exam" above. With it 7 of 49 did. All of them were written for the test. Nobody has measured it on real ones from beginning to end.
   Dutch is the weakest. In any language besides the seven only times, links, numbers and accounts are read by the rules, and the page says so. The second reader knows more languages, but that hasn't been measured.
2. The honest chats it was tried on are between friends and families. No real chats between honest couples who met online were available.
3. The points of the checklist are estimates. They haven't been set from real cases.
4. Photos have no free automatic reverse search. The fingerprints come from one volunteer site, and the AI detector is weak.
5. Dating apps, Facebook, Instagram and LinkedIn show nothing without an account.
6. No free source tells who owns a phone number.
7. Court, prison and licence records are mostly American, go by name alone, and leave out states and counties.
