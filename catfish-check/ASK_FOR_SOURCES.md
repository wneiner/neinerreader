# Ask another AI for more sources

Copy everything below the line into ChatGPT, Gemini, Perplexity, Grok or Claude. One with web search turned on works best.
Then paste its answer back to Claude Code: each source gets tried before it goes in.

---

I'm building a free, open-source tool that helps people check whether someone they met online (dating app, social media, chat) is a romance or investment scammer. It runs on the user's own computer and only uses public information. People run it on someone who is already talking to them.

Find sources I DON'T have yet. The full list of what I use, and what I tried and dropped, is at the end. Read it first and don't repeat anything on it.

What the tool starts from: photos, usernames, email addresses, phone numbers, links, crypto wallets, bank accounts, documents, voice messages, the exported chat, and what the person claims (name, age, town, job, employer).

What I want most:
1. Datasets and lists I can download: scam sites, scam phone numbers, scam emails, scam wallets, mule bank accounts, fake companies, fake shipping firms, stolen photos (as hashes), scam scripts. Regulator and police lists from any country count, above all from Asia, Africa, Latin America, the Middle East and Eastern Europe.
2. Free APIs, or public pages a program may read, that say something about a username, email, phone number, domain, wallet, app or bank account.
3. Public registers that confirm or disprove a claim: licences, companies, ships, flights, universities, military, charities, in any country.
4. Open-source tools or models that run offline: AI-made images, voices and video, reused photos, forged documents, scam wording in languages other than English.
5. Newer platforms where scammers find people or move them to (dating, chat, games, live streaming, investment apps) that have public profile pages.
6. Clever indirect clues: something public that gives away age, place, time zone, language, or that two accounts belong to one person.

Rules. Leave out anything that:
- needs a login, a fake account, or getting around a block or robot check
- sells or shows leaked passwords or data stolen from computers
- searches for strangers by their face
- reveals private people's home addresses, politics, religion or health
- alerts the person being checked, such as by sending them a mail or a password reset
- costs money, unless there is a free tier (then say how much is free)

For each source give one table row with: name | exact URL of the API, file or page | what it tells me | input it needs | key or free tier | how fresh it is and how big | licence or terms | one known-good test (an input and the answer it should give) | how sure you are that it works today (checked now / from memory).

Also:
- Open each URL if you can. If you couldn't, say so. Don't invent URLs. A short list that works beats a long one that doesn't.
- Put the most useful first, and say in one line why it beats what I have.
- If something on my "dropped" list works again or has a new way in, tell me how.
- After the table, name five gaps in my list that no free source seems to fill.

## What I already use

### Usernames

- Sherlock: Which of about 550 sites have the username
- WhatsMyName: The same for about 640 sites, checked by both the status code and the words on the page
- Maigret: A slower, deeper scan (skipped with --quick)
- socialscan: Whether the big platforms have the username or email taken
- Bluesky, Mastodon, Keybase, Duolingo, Steam, Chess.com, Lichess, Docker Hub, Hacker News, dev.to, Codeforces, Gravatar, Freelancer, Calendly, HackerRank, Mixcloud, Dailymotion, Wattpad, Minds, eToro, Vivino, Speedrun, Trello, Substack, Hugging Face, iNaturalist, GitLab, Kick: Age of the account, name, place, bio, picture and links, as far as each site has them
- TikTok, YouTube, SoundCloud, Linktree, about.me, Pinterest, Flickr, Letterboxd, Clubhouse, Spotify: The same, read from the public page
- Disqus, Gettr, WordPress blogs, Imgur, DeviantArt, Tumblr, osu!, Untappd, TradingView, Farcaster: What each shows: name, place, age, picture, start date or first post
- crates.io, RubyGems, npm: For people who say they write programs: name and proven GitHub account, or the email address they publish there, which becomes a new lead
- BandLab, Audiomack, Myspace, Lemmy, Fandom, Instructables, Strava, Fansly: The same
- OpenStreetMap: Since when somebody draws the map, and where
- AllMyLinks, Bio Site: Name, picture, links, and for the first the start date
- Matrix: The name shown on the network behind the chat app Element
- Bluesky's directory, Steam, osu!: What an account was called before, and until when
- Threads: Name, bio and picture
- Tinder: First name, age, photo, job, school, start date and whether a selfie was checked, for people who chose a public username
- InterPals, DateInAsia: Age, place, and for the second also family, education and photo
- memory.lol: What an X account was called before, and when
- Twitch, through DecAPI: Age of the account and picture
- PayPal.Me: The name PayPal shows to anyone about to pay that page
- Bluesky, Mastodon, Lichess, Chess.com, GitHub again: The hours at which the account posts or plays, which give its night and so its time zone away
- X, through FxTwitter: The same
- GitHub, Reddit, Telegram: The same
- Arctic Shift: When a Reddit account was first and last active, also when Reddit turns us away
- Wikidata: Whether a username is the official account of someone well known, which fake profiles borrow

### Email

- LeakCheck: How many known data leaks the address is in and since when
- GitHub commit search: A name and GitHub username, if they ever published code with it
- Gravatar: Name, picture, place, job and accounts whose ownership was checked
- StopForumSpam: Spam reports
- Proton: When a Proton address was made
- Disposable-domain list: Whether it is a throwaway address
- RDAP and Google DNS: Age of the domain, whether it can receive mail, and who runs it: Google, Microsoft, or the cheap kind that comes with a domain name
- Microsoft sign-in page: Whether an Outlook, Hotmail, Live or MSN address exists
- Kickbox: A second opinion on throwaway providers
- University domains list (Hipo): Which university an address belongs to
- Microsoft sign-in page: The company name behind a business address that uses Microsoft 365
- Holehe (--email-probe): Which sites it is registered on

### Phone

- phonenumbers: Whether it is valid, its type, region and time zone
- FTC Do Not Call complaints, through USA Caller Lookup: How many people complained, since when and about what (US numbers)
- FCC complaints: The same from the other US authority
- Offline list from Scamhaters United: Whether a number, email address or account is in one of 12,339 posts about scammers, however it is written
- WhatsApp: The name and picture of a business account behind a number
- Ofcom's number register: Which company a British mobile number's block was given to, and blocks that no company has
- The phone library's list of companies: The same for most other countries, offline, so numbers for rent from Onoff, Twilio, MessageBird, Voxbone and others show
- Local Calling Guide: Which phone company got that block of numbers, and whether it supplies app numbers
- RoboKiller, Should I Answer: How many people were called by a US number, how many complained, and the last day it rang
- The SEC's warning list, from OpenSanctions: Whether a fake or unregistered firm uses the number or email address, also for the ones in the chat and in documents
- SpamCalls.net: Reports about numbers from any country
- Fragment: Whether a +888 number, the anonymous kind that Telegram sells, was sold, when, and to which wallet
- Numbers kept free for films, by the phone authorities of the US, Canada, the UK and Australia: Whether the number was made up
- Throwaway number list: Whether it is one of the public numbers anyone can read messages on
- Castle's list of throwaway numbers: The thousand public numbers used most for signing up right now, renewed every day

### Links they sent

- Verisign and RDAP: When the site was registered and through whom
- Verisign and RDAP again: Where the company that registered the site takes complaints, for the report you can send
- Wayback Machine, or Portugal's Arquivo.pt: The words of the site from the newest saved copy: promises of a fixed profit, a fee before you can withdraw, the wording of ready-made investment sites, "since 2009" on an address from last month, a licence it claims, and any email, number, wallet or Telegram name on it that is also theirs
- Tesseract: The same words from the screenshot urlscan.io has, when no copy was saved
- Companies House, by number: Whose British company number stands on the site, and whether that company still exists
- Posts of a public Telegram channel: When it began, its newest posts, and the same promises and contacts as on a site
- ScamWeb, a collection made by researchers (CC BY 4.0): 1,429 investment, job, loan, romance and bank scam sites they looked at one by one
- urlscan.io screenshots: What the site looked like when somebody else had it scanned, so nobody has to open it
- ESMA, the EU's market authority: 690 crypto firms without a licence, and the 440 that have one
- crt.sh: The first security certificate, for endings that publish no dates
- Safety filters of Cisco OpenDNS, Control D, Cloudflare, Norton Safe Web and SURBL: Whether they block it as malware or phishing
- Google Safe Browsing, through its public safety page: Whether Chrome shows a red warning
- Tranco: Whether it is one of the million most visited sites
- Sucuri SiteCheck: Whether virus scanners have the site on a blacklist, whether it is switched off or sends visitors to another site, and whether it is built with the ready-made kit for "daily profit" schemes
- Brand names, compared on this computer: Whether the address imitates one of 50 brands
- CoinGecko: Whether a trading site is one of the exchanges people really use
- urlscan.io: Earlier scans and the page title
- Google DNS, ipinfo.io: Where it is hosted
- California DFPI, CFTC and SEC: Official warnings
- CERT Polska, Singapore's MAS, Hong Kong's HKMA, Switzerland's FINMA, France's AMF, Belgium's FSMA, Malaysia's SC and central bank, Lithuania's central bank: Official warnings: a national list of dangerous sites, fake bank sites, and unlicensed investment firms
- Turkey's cyber security agency, through a copy made every day: 487,000 sites
- France's AMF again: 420 email addresses of people who sold loans and investments under false names, compared with every address they used
- The FBI's list of sites run through Funnull: 332,696 sites of a network that ran investment scams
- Australia's ASIC (Moneysmart): 4,500 sites, 3,100 email addresses, 1,300 phone numbers, 270 bank accounts and 3,700 firm names from its investor alert list, compared with their contacts, the chat, documents and their employer
- Hong Kong's SFC, Cyprus's CySEC and Chile's CMF: 1,000, 760 and 350 sites of suspicious, not approved or unsupervised investment firms, crypto platforms and lenders
- The Storage Spoofing working group in Rotterdam: 1,400 sites of invented oil storage and shipping firms, a job many fake profiles claim
- Taiwan's police: 30,000 fake investment and betting sites, and 105,000 scam sites they had blocked
- Britain's FCA, through the open OCODATA list: 1,900 sites of firms without permission and copies of real ones, up to November 2026
- Russia's central bank: 61,000 sites of pyramid schemes and firms without a licence
- GoFundMe: Who runs a campaign, for whom, from where and since when
- OpenStreetMap, for map links: The town a map link points to
- Payment pages of Paystack, Flutterwave, Razorpay and eight others: In which countries they pay out
- Artists Against 419: Fake banks, couriers and companies, listed by volunteers since 2003
- FDIC: Whether a site that calls itself a bank is the address of an insured US bank
- urlscan.io again: Other sites with exactly the same page title, since scam sites are sold as kits, and what others marked it as
- Discord, Telegram, WhatsApp: What an invite link leads to: name, size and age of the group
- Viber, KakaoTalk, LINE: The name of the group behind an invite link
- Monzo: Whose name is on the page they want you to pay
- App Store, Google Play: Who made an app, since when, and how many people use it
- PayPal.Me: Whose name is on the page they want you to pay
- Numbers in the address of a post on X, TikTok, Instagram, LinkedIn or Discord: The day it was put online
- MetaMask, ScamSniffer, PhishDestroy, Jarelllama, Global Anti-Scam Org, DurableNapkin, Crypto Scam Feed, Spam404, OpenPhish, Polkadot, CryptoScamDB, Watchlist Internet, Vietnam's Chống Lừa Đảo, The DSP Project, SCAMA.NET: Fifteen scam lists run by volunteers

### Crypto wallets

- US sanctions list (OFAC): Bitcoin, Ethereum, Tron, USDT and USDC addresses it is illegal to pay
- ScamSniffer, MyEtherWallet and two public copies of Etherscan's phishing marks: About 10,000 known scam wallets
- "Double and Nothing", a study of fake giveaways: 2,069 addresses (Bitcoin, Ethereum, XRP, Cardano, Tron) from sites that promised to double coins, January to June 2022
- Israel's seizure orders, the FBI's Lazarus list, Ransomwhere: Wallets seized for paying for terrorism, used by North Korea's hackers, or paid by victims of computer blackmail
- GoPlus: Links to phishing, theft, laundering and blackmail (Ethereum, Tron)
- Blockchair, mempool.space, TronGrid, Blockscout, TON API: Activity, balance, age and public labels
- Circle's own contract: The same for USDC
- BNB Chain's public node: USDT balance and number of payments there
- Tether's own contract: Whether the wallet is frozen, which happens when police or a court ask
- TronGrid and Blockscout transfers, Tronscan labels, a public copy of Etherscan's labels: How many people paid in, and where the money went next
- WalletExplorer: Which exchange a Bitcoin address belongs to, or the one the money went to
- Solana's public node, XRPScan, Litecoin Space: Balance, age and owner of Solana, XRP and Litecoin wallets
- GoPlus, for coins: Whether the address is a coin, whether it can be sold again, what selling costs, and whether it only pretends to be USDT or USDC
- DexScreener: How much money is in the markets of a coin and since when it is traded
- RugCheck: Whether a Solana address is a coin, and its serious risks
- Bitcoin Who's Who: How often visitors reported a Bitcoin address
- Stellar's public node, Koios, Blockchair again: Balance of Stellar, Cardano and Dogecoin wallets
- web3.bio: A name registered for the wallet, and accounts tied to it

### Their story

- NPI Registry: US doctors, nurses and other health workers
- FINRA BrokerCheck: US brokers and advisers
- Licence registers of Colorado, Connecticut, Delaware, Illinois, Texas (trades) and Washington (health): Licence, status, town and first year
- Texas boards of nursing, medicine, real estate and insurance; New York real estate and hairdressing; Colorado real estate; Washington contractors and accountants; Oregon contractors: Licence, status, town and first year
- New York registers of notaries, crane operators, blasters, pyrotechnicians, elevator, asbestos and mold workers, home inspectors, appraisers, outdoor guides and horse racing; Texas notaries, home inspectors and horse racing; Colorado notaries; Delaware notaries and ambulance crews; Oregon and Vermont building trades; Oregon notaries: Licence, status, town and first year, only when they say they do that work there
- New York corporations by their chairman, Texas sales tax permits, Colorado and Oregon firms by the people named in them: Firms in their name, when they say they run one, and whether their employer is among them
- New York's register of model agencies: Whether the agency that wants to "sign" somebody there is registered, which the law asks of it
- Texas roster of professional engineers: Branch, employer and year of the licence, when they say they are an engineer in Texas
- New York attorney register: Lawyers registered in New York
- ORCID, OpenAlex: Published research and where they work
- Company registers of New York, Texas, Colorado, Connecticut, Oregon, the UK, Australia, Singapore, Estonia, Norway, Finland, Czechia and France, and GLEIF: Whether their employer exists, and since when
- ProPublica: Whether an American charity of that name files with the tax office
- NPI Registry, for employers: Whether a hospital or clinic of that name exists, and its phone number
- Open list of card numbers: Which bank gave out a card they sent the number of, in which country, and whether it is prepaid
- Census and Social Security name counts: How many Americans share the name, so you know what a record under it is worth
- Wikipedia, and IMDb when it has nothing: Whether someone well known has the name, which fake profiles borrow
- US Census address file, OpenStreetMap: Whether an address they gave exists, and what is there
- US ZIP codes, from the open library zipcodes: Whether the ZIP code of an address exists, belongs to that town, and how far that is from where they say they live
- Reddit archives (Arctic Shift, PullPush): Posts on r/Scams that mention their number, email, unusual username or wallet
- Scamhaters United: Posts since 2016 with fake profiles, stolen photos, numbers and email addresses
- Lyzem: Public Telegram groups and posts that mention them
- US Bureau of Prisons (--records): Whether someone of that name was in a federal prison since 1982, with age and dates
- US Justice Department (--records): Whether the name is in one of 340 announcements about romance scams and money mules
- Texas state prisons (--records): Whether someone of that name is there now, when they say they live in Texas
- VesselFinder: Whether a ship they named exists, its kind, age and flag
- Check digits of ship numbers (IMO), containers and air freight: Whether a number they gave can be real, and which airline's freight it is
- ADSBdb: Where a flight they named goes
- Taiwan's police, accounts abroad: 2,671 bank accounts outside Taiwan that victims were told to pay into, reported since 2020
- ROR, the open register of research institutions: Whether the university, hospital or institute they say they work for exists, its real site, town and age, and whether their email address belongs to it
- Bank codes of 45 countries, from the open library schwifty: Which bank an account is at, without asking anyone
- openIBAN: The same for Germany, Austria, Switzerland, Belgium, the Netherlands, Luxembourg and Liechtenstein, only when that list couldn't be fetched
- Razorpay's list of Indian bank codes: Bank, branch and town
- Federal Reserve routing directory of 2018 (the last one open to everyone), a SWIFT list, UK sort codes: Which bank a number in the chat belongs to, and whether that bank stands behind money apps
- Position of the sun, worked out here: Whether "watching the sunset" can be true where they say they live
- Nager.Date: Whether "it's a public holiday here" is true in their country, and in which one it is
- Open-Meteo: What the weather was where they say they live, on the days they described it
- US Geological Survey: Whether there was an earthquake people could feel where they say they live, when they wrote about one

### Photos, emails and chat

- OpenStreetMap: The town a photo was taken in, if the file holds a position
- StopForumSpam: Whether the internet address an email came from was reported for spam
- ipinfo.io, Tor and VPN lists: Where an email was sent from, and whether that place means anything
- Fingerprints of 66,898 pictures on Scamhaters United: Whether a photo is one that scammers use
- pdftotext, Tesseract: Words, addresses, numbers and links in documents
- File names, Facebook's hidden mark, camera clocks and serial numbers: Where a photo came from, with a link to the original when the name holds its number, and whether two cases have the same source
- faster-whisper with OpenAI's Whisper model (setup --with-voice): What is said in voice messages, written down on this computer
- Marks inside voice files: Whether the file names a voice generator such as ElevenLabs, whether it was sent as a file and not recorded in the app, and whether two cases have the same recording
- Times in the chat: Long answers that came quicker than anyone can type, and whole days without a pause for sleep
- Fingerprints of 43,000 love quotes, from the open Quotes-500K collection: Whether a message was copied from one
- Fingerprints of letters on Scamhaters United, and of 4,174 fraud letters from before 2008 (CLAIR collection, Dragomir Radev, CC BY 3.0): Whether a message goes word for word like one that a scammer sent to somebody else
- Word weights from the same letters, against ordinary messages from public collections (Taskmaster, Topical-Chat and Schema-Guided Dialogue of Google and Amazon, ABCD, Banking77, CLINC150, PersonaChat, the NUS and UCI collections of text messages) and office emails (the Enron collection): Whether a message is worded like the letters scammers send about money
- Weights of some 90 small signs, worked out from chats written for this program and the same public collections: What several messages together add up to
- Home country of mail providers such as mail.ru, rediffmail.com and yahoo.co.uk: A weak hint about where an address was opened
- Word lists for six languages besides English: Scam phrases, names, ages and places in Spanish, Portuguese, French, German, Italian and Dutch
- Payment apps and banks of 20 countries, by name: Whether money should go through an app or a bank of a country they never mentioned
- Check digits of UPS, USPS and postal parcel numbers: Whether a parcel number can be real
- Tesseract, ZBar: Watermarks, @usernames, links and QR codes in pictures, and chats from screenshots
- dlib (--faces): Whether photos show the same person
- ExifTool, ffmpeg, AI markers, photo matching, chat patterns: See the README

### Only with the user's own key

- Google Cloud Vision
- Brave Search
- Twilio Lookup
- IPQualityScore
- VirusTotal
- CourtListener
- urlscan.io
- Chainabuse
- Claude

### Links to click by hand

- Username tools: WhatsMyName (web), Dating sites on Google, Telegram search (Lyzem), Dark web search (Ahmia)
- Email: Google, Google + scam terms, Have I Been Pwned
- Claimed name: Google name + location, Google Images, LinkedIn people, Name + scam terms
- People search (free, US): TruePeopleSearch, FastPeopleSearch, That's Them, CyberBackgroundChecks, VoterRecords, FamilyTreeNow
- Records & safety: Sex offender registry (NSOPW), Court cases (CourtListener), Court records (JudyRecords), Federal inmate locator, State court websites, VINELink custody status, Obituaries (claims of a late spouse), Facebook people search
- Who owns the email: That's Them email, Epieos (free preview), OSINT Industries (paid)
- Reverse image search: Google Lens, Bing Visual Search, Yandex Images, TinEye, Lenso.ai, Copyseeker, Baidu Images
- Face search: PimEyes (free tier), FaceCheck.ID (free tier), Search4faces (VK, TikTok)
- Stock & edited photo checks: Shutterstock reverse search, Getty Images search by image, Adobe Stock visual search, Pinterest visual search, FotoForensics (edit detection), Forensically, GeoSpy (where was it taken), SunCalc (check shadows)
- Video & voice: Deepware deepfake scanner, Hive AI detector, ElevenLabs AI speech classifier, InVID verification plugin
- Account age & authenticity: How: Instagram, How: Facebook Page transparency, Social Blade (follower history), HypeAuditor fake-follower check
- AI image checks: Content Credentials verify, Hive AI detector, Illuminarty, AI or Not, Sightengine
- Scam databases: ScamDigger, SCARS photo galleries, ScamWarners forum, RomanceScam.org, ScamSurvivors, Stop-Scammers, Scamalytics, BBB Scam Tracker, Reddit r/Scams
- Investment & crypto warnings: California DFPI scam tracker, CFTC RED list, SEC PAUSE list, UK FCA warning list, Australia investor alert list, IOSCO I-SCAN (all regulators), Chainabuse
- Report it: FTC (US), FBI IC3 (US), AARP Fraud Watch helpline, Report Fraud (UK), Scamwatch (Australia), Canadian Anti-Fraud Centre
- Username: Google, Google + scam terms, Reddit mentions, Instagram, TikTok, Snapchat, Facebook
- Phone: Truecaller, Sync.me

## What I tried and dropped, and why

- Lists of Telegram channels, and more pages with throwaway numbers: Nothing in them that would tell a scammer from anybody else
- A copy of the FTC's call complaints as one file: The page already asks for the same complaints number by number
- Tests that say whether a voice is made by a computer: A wrong answer would hurt an honest person, and it couldn't be measured here on real recordings
- Face search of strangers, stolen-computer data, leaked passwords: Some paid services sell these
- Bing's search feed: Ignores the quotes, so an exact number or address brings up pages that don't have it
- Google News: The feed is only for reading news, and nobody's number or address is in the news
- Snapchat, VSCO, Picsart, Last.fm, LibraryThing, solo.to, Weibo: Turn away programs
- Xbox: Only a score and the games played
- Likee, AO3, Lnk.Bio, bunq.me: No details without a browser, too busy, or no name shown
- ScamDigger, Signal-Arnaques, scammer.info, ScamDB, delphifaq: Turn away programs, or didn't answer
- Sweden's number register: Turns away programs
- Number registers of France, Poland, Germany and Switzerland, and payment pages of bunq and monobank: Couldn't be tried yet
- Romance scam letters of Aston University, and collections of made-up scam chats: On request only, or not real
- Instagram, Facebook, Snapchat, LinkedIn: Need a login or refuse automatic lookups
- Reddit's own search, Wayback Machine: Often refuse
- Venmo, Cash App, Vimeo: Their public profile pages no longer answer
- Roblox, Scratch: Mostly children
- Medium, Behance, Patreon, Gab, Ko-fi, Beacons, bio.link, Goodreads, Revolut, Wise, Kik: Turn away programs, or no longer say whether an account exists
- Discogs, MyAnimeList, Last.fm, LeetCode, Faceit, Unsplash, Poshmark, eBay: Little about a person, a key needed, or they turn away programs
- Hudson Rock, Snusbase and other stolen-computer data: Shows what was taken from victims' computers
- Hinge, Bumble, Match, OkCupid, Plenty of Fish, Zoosk, Badoo, Grindr, Facebook Dating: No public profiles, and searching them needs fake accounts
- Nextdoor: Nothing is public
- MeetMe, Tagged, FriendFinder, Mingle2, Couchsurfing, Meetup: Didn't answer, or show nothing without an account
- Arrest logs, mugshot sites, county jails: No national list the public may search, and mugshot sites live off people who were never convicted
- US campaign donations (FEC): Would show a person's politics
- Ahmia (dark web search): Needs a browser now
- Google Books, Goodreads and lyrics sites, for copied love messages: Over their limit, turn away programs, or would have to be sent the chat
- CFPB complaints: Its search no longer looks inside the complaints
- The photo galleries of SCARS (73,000 pictures on scammerphotos.com and romancescamsnow.com): A small charity's own server, and its terms forbid copying
- Nairaland, ArtStation, BoardGameGeek, Connecting Singles, MocoSpace, OK.ru, SlideShare, LiveJournal, PeoplePerHour, MyAnimeList: Turn away programs, or show nothing without an account
- YouMail, Nomorobo, Unknown Phone, Who Called: Turn away programs, or no answer about the number itself
- UK doctors and solicitors, Australian health workers, US futures brokers (NFA): Only a form for people, or refuse programs
- Warning list of the Philippines' SEC, dataset of Cameroonian scam reports (Stop Arnaque 237): No site addresses, or numbers replaced by codes
- TweetFeed, scam sites named on X: 671 that no other list has, many of them pages on shared hosts
- Neural Scam Artist's 58,000 scam emails: Couldn't be tried yet, they are on Google Drive
- Warning lists of Luxembourg, Sweden, Norway and Italy: No addresses in them, gone, or only a search box
- Pages of scam sites as urlscan.io saved them: Only with an account now
- Newer lists of US routing numbers: The Federal Reserve stopped publishing them in 2018
- Truth Social, Rumble, Bandcamp, Rate Your Music, Depop, Geocaching, Pokec: Turn away programs, or show little about a person
- Warning lists of Germany's BaFin, the Dutch AFM, Spain's CNMV, France's ABE Info Service, New Zealand's FMA, Canada's CSA and Wisconsin's DFI: Refuse automatic downloads, or are only a search box
- State prisons of Florida and New York, Florida and California licences: Behind a check for robots
- GDELT news, Mojeek, Yep, Stract: Refuse, or need a key
- emailrep.io, URIBL: Turn away programs
- ScamSandbox: Whatever you ask it to check becomes public
- MusicBrainz, DBpedia, for well-known people: No way to see how well known somebody is
- Trustpilot, UK FCA, Washington DFI, Tellows, Who Called Me, ScamWarners: Turn away programs
- 419scam.org, ScamSearch, Scamalytics, routingnumbers.info: Gone, need an account, or sold to companies only
- StopForumSpam for usernames: Short names are all "reported"
- FBI and Interpol wanted lists: A name on a made-up profile says nothing, and a real person with that name would look guilty
- Tools that guess nationality, age or gender from a first name: Guesses about people from their name
- Shodan, reverse IP lookups: Scam sites share servers with thousands of others
- Common Crawl: Didn't answer
- Danish company register: A few questions a day per connection
- Have I Been Pwned: Needs a paid key for email lookups
- XposedOrNot: No dates, which is the useful part
- DeHashed, IntelX, Snusbase: Sell access to leaked passwords and private data
- PimEyes, FaceCheck.ID and Clearview through code: Face recognition of strangers
- Pipl, Spokeo, BeenVerified, Social Catfish: Paid, and no way in for one person's tool
- PGP key servers: Almost nobody has a key, and anyone can upload one in another's name
- FAA pilot register, CMS doctors: Refuse automatic downloads
- SEC adviser search: The same people as BrokerCheck
- IOSCO I-SCAN (48,850 warnings from all regulators): The key has to be requested from them
- Australia's investor alert list: Refuses automatic lookups
- AlienVault OTX: Flags too many ordinary sites
- GoPlus phishing check for sites: Missed a site that the scam lists have
- Quad9, DNS4EU, CIRA: Their answers can't be read from here
- AdGuard, CleanBrowsing: Block adverts too, or time out often and catch little
- Cert Spotter: Only shows current certificates, not the first one
- ipapi.is: The free answers leave out the VPN part
- Block List Project, KADhosts, RPiList: Flag ordinary sites such as Trustpilot, Binance US and Frontiers
- Blockscout for Polygon, Base and Arbitrum: Asks for proof of being human after a few questions
- Hagezi, Phantom and other block lists: Adverts and trackers, copies of lists already in, or no longer there
- OpenCorporates: Needs a key
- Canada's company register: Didn't answer
- Programs that try an email address in sign-up forms, such as user-scanner: One of the dating sites then sends the person a password mail, others get a half-made account, and it gives away who is on a dating site
- Dating site block lists such as AntiSocial UK: Closed in 2025, and real companies were on it
- ShadowWhisperer, Infinitytec, Dandelion Sprout, IP logger lists, discord-phishing-links: Ordinary, well-known sites on them, copies of lists already in, or no longer looked after
- Honeypot.is: Calls the real USDT a high risk
- Wikimedia Commons, for the exact same picture: Apps change every picture they send, so it is never the exact same file
- Iowa's and Connecticut's lists of firms by person: Changed its pages, and has home addresses
- India's stock exchange BSE, list of fake apps and links: Complaints as investors typed them, with sec.gov and orcid.org among the sites
- The Czech smejdb: Web shops people complained about, some of them large and real
- Regulators of Kuwait, Ontario and Dubai, India's central bank, Nigeria's list of loan apps: Kuwait's 134 entries are mostly social media pages, Ontario's list only loads in a browser, Dubai's and Nigeria's have names without sites, and India's 95 are well-known brokers without a licence there
- The list of US credit unions (NCUA): Has no website addresses, so it can't tell a real one's site from a copy
- Regulators of Ireland, British Columbia, Austria and Japan: The first two only show their list to a browser
- Britain's SRA, warnings about fake solicitors: The page has the newest 16, under the names of the honest lawyers who are being copied
- Company and tax registers of Poland, Brazil and the EU (VAT): They answer, but need a tax number, which hardly ever comes up, and Brazil's shows the owners' age group
- mnemonic's history of site addresses: Doesn't add to what the page already says about where a site is hosted
- An academic list of Ethereum Ponzi contracts: About 190 contracts, all of them old
- Ukraine's list of scam numbers, the Philippines' warnings: 82 numbers, and warnings without site addresses
