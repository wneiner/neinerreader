# Where catfish-check looks

Searched for in December 2026, and each automatic source was tried against the live service before it went in. "Is told" is what leaves your
computer. Nobody is told why you ask, and the person you're checking isn't told anything.

A source that refuses, breaks or is over its limit shows as "couldn't be checked", never as "nothing found".

## Automatic and free, no key

### Usernames

| Source | What it gives | Is told |
|---|---|---|
| Sherlock | Which of about 550 sites have the username | Username |
| WhatsMyName | The same for about 640 sites, checked by both the status code and the words on the page | Username |
| Maigret | A slower, deeper scan (skipped with `--quick`) | Username |
| socialscan | Whether the big platforms have the username or email taken | Username, email |
| Bluesky, Mastodon, Keybase, Duolingo, Steam, Chess.com, Lichess, Docker Hub, Hacker News, dev.to, Codeforces, Gravatar, Freelancer, Calendly, HackerRank, Mixcloud, Dailymotion, Wattpad, Minds, eToro, Vivino, Speedrun, Trello, Substack, Hugging Face, iNaturalist, GitLab, Kick | Age of the account, name, place, bio, picture and links, as far as each site has them | Username |
| TikTok, YouTube, SoundCloud, Linktree, about.me, Pinterest, Flickr, Letterboxd, Clubhouse, Spotify | The same, read from the public page | Username |
| Disqus, Gettr, WordPress blogs, Imgur, DeviantArt, Tumblr, osu!, Untappd, TradingView, Farcaster | What each shows: name, place, age, picture, start date or first post. Farcaster also shows the X account and wallets they proved to own | Username |
| crates.io, RubyGems, npm | For people who say they write programs: name and proven GitHub account, or the email address they publish there, which becomes a new lead | Username |
| BandLab, Audiomack, Myspace, Lemmy, Fandom, Instructables, Strava, Fansly | The same. Strava shows a full name, Audiomack mostly has people in Nigeria and Ghana, Myspace has pages from fifteen years ago, and pictures on Fansly are often stolen for fake profiles | Username |
| OpenStreetMap | Since when somebody draws the map, and where. People do that mostly where they live | Username, and the spot to about a kilometre |
| AllMyLinks, Bio Site | Name, picture, links, and for the first the start date | Username |
| Matrix | The name shown on the network behind the chat app Element | Username |
| Bluesky's directory, Steam, osu! | What an account was called before, and until when | The account |
| Threads | Name, bio and picture. It uses the Instagram username, so it shows a little of an Instagram account. When it only shows its login page, NASA's account is looked up as a test | Username |
| Tinder | First name, age, photo, job, school, start date and whether a selfie was checked, for people who chose a public username | Username |
| InterPals, DateInAsia | Age, place, and for the second also family, education and photo | Username |
| memory.lol | What an X account was called before, and when | Username |
| Twitch, through DecAPI | Age of the account and picture | Username |
| PayPal.Me | The name PayPal shows to anyone about to pay that page | Username |
| Bluesky, Mastodon, Lichess, Chess.com, GitHub again | The hours at which the account posts or plays, which give its night and so its time zone away | Username |
| X, through FxTwitter | The same. When the service is busy it says "not found" about everyone, so NASA's account is looked up as a test first | Username |
| GitHub, Reddit, Telegram | The same | Username |
| Arctic Shift | When a Reddit account was first and last active, also when Reddit turns us away | Username |
| Wikidata | Whether a username is the official account of someone well known, which fake profiles borrow | Username |

### Email

| Source | What it gives | Is told |
|---|---|---|
| LeakCheck | How many known data leaks the address is in and since when. An old address counts in their favour. Which sites leaked it isn't kept | Email |
| GitHub commit search | A name and GitHub username, if they ever published code with it | Email |
| Gravatar | Name, picture, place, job and accounts whose ownership was checked | A code made from the email |
| StopForumSpam | Spam reports | Email |
| Proton | When a Proton address was made | Email |
| Disposable-domain list | Whether it is a throwaway address | Nothing |
| RDAP and Google DNS | Age of the domain, whether it can receive mail, and who runs it: Google, Microsoft, or the cheap kind that comes with a domain name | Domain |
| Microsoft sign-in page | Whether an Outlook, Hotmail, Live or MSN address exists. Nobody gets a message | Email |
| Kickbox | A second opinion on throwaway providers | Domain |
| University domains list (Hipo) | Which university an address belongs to | Nothing |
| Microsoft sign-in page | The company name behind a business address that uses Microsoft 365 | Domain |
| Holehe (`--email-probe`) | Which sites it is registered on. The checks that would send them a message are off | Email |

### Phone

| Source | What it gives | Is told |
|---|---|---|
| phonenumbers | Whether it is valid, its type, region and time zone | Nothing |
| FTC Do Not Call complaints, through USA Caller Lookup | How many people complained, since when and about what (US numbers) | Number |
| FCC complaints | The same from the other US authority | Number |
| Offline list from Scamhaters United | Whether a number, email address or account is in one of 12,339 posts about scammers, however it is written. Asked about everything in the chat and in documents too | Nothing |
| WhatsApp | The name and picture of a business account behind a number. For an ordinary account nothing shows, and the tool says nothing | Number |
| Ofcom's number register | Which company a British mobile number's block was given to, and blocks that no company has | Nothing |
| The phone library's list of companies | The same for most other countries, offline, so numbers for rent from Onoff, Twilio, MessageBird, Voxbone and others show | Nothing |
| Local Calling Guide | Which phone company got that block of numbers, and whether it supplies app numbers | First six digits |
| RoboKiller, Should I Answer | How many people were called by a US number, how many complained, and the last day it rang | Number |
| The SEC's warning list, from OpenSanctions | Whether a fake or unregistered firm uses the number or email address, also for the ones in the chat and in documents | Nothing |
| SpamCalls.net | Reports about numbers from any country | Number |
| Fragment | Whether a +888 number, the anonymous kind that Telegram sells, was sold, when, and to which wallet | Number |
| Numbers kept free for films, by the phone authorities of the US, Canada, the UK and Australia | Whether the number was made up | Nothing |
| Throwaway number list | Whether it is one of the public numbers anyone can read messages on | Nothing |
| Castle's list of throwaway numbers | The thousand public numbers used most for signing up right now, renewed every day | Nothing |

### Links they sent

| Source | What it gives | Is told |
|---|---|---|
| Verisign and RDAP | When the site was registered and through whom | Domain |
| Verisign and RDAP again | Where the company that registered the site takes complaints, for the report you can send | Domain |
| Wayback Machine, or Portugal's Arquivo.pt | The words of the site from the newest saved copy: promises of a fixed profit, a fee before you can withdraw, the wording of ready-made investment sites, "since 2009" on an address from last month, a licence it claims, and any email, number, wallet or Telegram name on it that is also theirs. A copy from before the address was registered isn't used | Domain |
| Tesseract | The same words from the screenshot urlscan.io has, when no copy was saved | Nothing |
| Companies House, by number | Whose British company number stands on the site, and whether that company still exists | Company number |
| Posts of a public Telegram channel | When it began, its newest posts, and the same promises and contacts as on a site | Channel name |
| ScamWeb, a collection made by researchers (CC BY 4.0) | 1,429 investment, job, loan, romance and bank scam sites they looked at one by one. The list comes with the program. Shops were left out, because honest ones were among them | Nothing |
| urlscan.io screenshots | What the site looked like when somebody else had it scanned, so nobody has to open it | Nothing about you or the site |
| ESMA, the EU's market authority | 690 crypto firms without a licence, and the 440 that have one | Nothing |
| crt.sh | The first security certificate, for endings that publish no dates | Domain |
| Safety filters of Cisco OpenDNS, Control D, Cloudflare, Norton Safe Web and SURBL | Whether they block it as malware or phishing. One is a caution, two are serious | Site name |
| Google Safe Browsing, through its public safety page | Whether Chrome shows a red warning | Domain |
| Tranco | Whether it is one of the million most visited sites | Domain |
| Sucuri SiteCheck | Whether virus scanners have the site on a blacklist, whether it is switched off or sends visitors to another site, and whether it is built with the ready-made kit for "daily profit" schemes. Sucuri's scanner opens the site for this, so its owner may see a visit from Sucuri | Domain |
| Brand names, compared on this computer | Whether the address imitates one of 50 brands | Nothing |
| CoinGecko | Whether a trading site is one of the exchanges people really use | Nothing |
| urlscan.io | Earlier scans and the page title | Domain |
| Google DNS, ipinfo.io | Where it is hosted | Site name, IP address |
| California DFPI, CFTC and SEC | Official warnings. The SEC refuses programs, so its list comes from the copy OpenSanctions makes every day | Nothing |
| CERT Polska, Singapore's MAS, Hong Kong's HKMA, Switzerland's FINMA, France's AMF, Belgium's FSMA, Malaysia's SC and central bank, Lithuania's central bank | Official warnings: a national list of dangerous sites, fake bank sites, and unlicensed investment firms. Those of Switzerland, France, Malaysia and Lithuania through OpenSanctions | Nothing |
| Turkey's cyber security agency, through a copy made every day | 487,000 sites. Ordinary sites that were hacked are on it too, so it is only ever a caution | Nothing |
| France's AMF again | 420 email addresses of people who sold loans and investments under false names, compared with every address they used | Nothing |
| The FBI's list of sites run through Funnull | 332,696 sites of a network that ran investment scams | Nothing |
| Australia's ASIC (Moneysmart) | 4,500 sites, 3,100 email addresses, 1,300 phone numbers, 270 bank accounts and 3,700 firm names from its investor alert list, compared with their contacts, the chat, documents and their employer. Phone numbers from before 2020 are left out, because numbers get new owners. Licensed for reuse with credit to Moneysmart. A firm that isn't on it can still be a fake one | Nothing |
| Hong Kong's SFC, Cyprus's CySEC and Chile's CMF | 1,000, 760 and 350 sites of suspicious, not approved or unsupervised investment firms, crypto platforms and lenders. Known brokers with a licence elsewhere are on them too, so for a site that is well known or old it is only a caution | Nothing |
| The Storage Spoofing working group in Rotterdam | 1,400 sites of invented oil storage and shipping firms, a job many fake profiles claim | Nothing |
| Taiwan's police | 30,000 fake investment and betting sites, and 105,000 scam sites they had blocked | Nothing |
| Britain's FCA, through the open OCODATA list | 1,900 sites of firms without permission and copies of real ones, up to November 2026 | Nothing |
| Russia's central bank | 61,000 sites of pyramid schemes and firms without a licence. Brokers with a licence elsewhere are on it too, so a well-known site is only a caution | Nothing |
| GoFundMe | Who runs a campaign, for whom, from where and since when | Campaign |
| OpenStreetMap, for map links | The town a map link points to | The position, to about a kilometre |
| Payment pages of Paystack, Flutterwave, Razorpay and eight others | In which countries they pay out | Nothing |
| Artists Against 419 | Fake banks, couriers and companies, listed by volunteers since 2003 | Site name |
| FDIC | Whether a site that calls itself a bank is the address of an insured US bank | Nothing |
| urlscan.io again | Other sites with exactly the same page title, since scam sites are sold as kits, and what others marked it as | Page title |
| Discord, Telegram, WhatsApp | What an invite link leads to: name, size and age of the group | Invite code |
| Viber, KakaoTalk, LINE | The name of the group behind an invite link | Invite code |
| Monzo | Whose name is on the page they want you to pay | Page name |
| App Store, Google Play | Who made an app, since when, and how many people use it | App ID |
| PayPal.Me | Whose name is on the page they want you to pay | Page name |
| Numbers in the address of a post on X, TikTok, Instagram, LinkedIn or Discord | The day it was put online | Nothing |
| MetaMask, ScamSniffer, PhishDestroy, Jarelllama, Global Anti-Scam Org, DurableNapkin, Crypto Scam Feed, Spam404, OpenPhish, Polkadot, CryptoScamDB, Watchlist Internet, Vietnam's Chống Lừa Đảo, The DSP Project, SCAMA.NET | Fifteen scam lists run by volunteers. One is a caution, two or more are serious | Nothing |

### Crypto wallets

| Source | What it gives | Is told |
|---|---|---|
| US sanctions list (OFAC) | Bitcoin, Ethereum, Tron, USDT and USDC addresses it is illegal to pay | Nothing |
| ScamSniffer, MyEtherWallet and two public copies of Etherscan's phishing marks | About 10,000 known scam wallets | Nothing |
| "Double and Nothing", a study of fake giveaways | 2,069 addresses (Bitcoin, Ethereum, XRP, Cardano, Tron) from sites that promised to double coins, January to June 2022. Seen on two sites or more is serious, once is a caution, and so is any XRP address, because an exchange's customers share one | Nothing |
| Israel's seizure orders, the FBI's Lazarus list, Ransomwhere | Wallets seized for paying for terrorism, used by North Korea's hackers, or paid by victims of computer blackmail. Through OpenSanctions | Nothing |
| GoPlus | Links to phishing, theft, laundering and blackmail (Ethereum, Tron) | Address |
| Blockchair, mempool.space, TronGrid, Blockscout, TON API | Activity, balance, age and public labels | Address |
| Circle's own contract | The same for USDC | Address |
| BNB Chain's public node | USDT balance and number of payments there | Address |
| Tether's own contract | Whether the wallet is frozen, which happens when police or a court ask | Address |
| TronGrid and Blockscout transfers, Tronscan labels, a public copy of Etherscan's labels | How many people paid in, and where the money went next. When it reached an exchange, that exchange can tell the police who owns the account | Address, and the first few it paid |
| WalletExplorer | Which exchange a Bitcoin address belongs to, or the one the money went to | Address |
| Solana's public node, XRPScan, Litecoin Space | Balance, age and owner of Solana, XRP and Litecoin wallets | Address |
| GoPlus, for coins | Whether the address is a coin, whether it can be sold again, what selling costs, and whether it only pretends to be USDT or USDC | Address |
| DexScreener | How much money is in the markets of a coin and since when it is traded. A coin nobody trades can't be sold, whatever the page with the "profit" says | Address |
| RugCheck | Whether a Solana address is a coin, and its serious risks | Address |
| Bitcoin Who's Who | How often visitors reported a Bitcoin address. Anyone can, so it is a caution | Address |
| Stellar's public node, Koios, Blockchair again | Balance of Stellar, Cardano and Dogecoin wallets | Address |
| web3.bio | A name registered for the wallet, and accounts tied to it | Address |

### Their story

| Source | What it gives | Is told |
|---|---|---|
| NPI Registry | US doctors, nurses and other health workers | Name, state |
| FINRA BrokerCheck | US brokers and advisers | Name |
| Licence registers of Colorado, Connecticut, Delaware, Illinois, Texas (trades) and Washington (health) | Licence, status, town and first year | Name |
| Texas boards of nursing, medicine, real estate and insurance; New York real estate and hairdressing; Colorado real estate; Washington contractors and accountants; Oregon contractors | Licence, status, town and first year. The gender, race and birth year some of them publish aren't asked for | Name |
| New York registers of notaries, crane operators, blasters, pyrotechnicians, elevator, asbestos and mold workers, home inspectors, appraisers, outdoor guides and horse racing; Texas notaries, home inspectors and horse racing; Colorado notaries; Delaware notaries and ambulance crews; Oregon and Vermont building trades; Oregon notaries | Licence, status, town and first year, only when they say they do that work there. Home addresses, numbers and birth dates some of them publish aren't asked for | Name |
| New York corporations by their chairman, Texas sales tax permits, Colorado and Oregon firms by the people named in them | Firms in their name, when they say they run one, and whether their employer is among them | Name |
| New York's register of model agencies | Whether the agency that wants to "sign" somebody there is registered, which the law asks of it | Name of the agency |
| Texas roster of professional engineers | Branch, employer and year of the licence, when they say they are an engineer in Texas | Name |
| New York attorney register | Lawyers registered in New York | Name |
| ORCID, OpenAlex | Published research and where they work | Name |
| Company registers of New York, Texas, Colorado, Connecticut, Oregon, the UK, Australia, Singapore, Estonia, Norway, Finland, Czechia and France, and GLEIF | Whether their employer exists, and since when | Company name |
| ProPublica | Whether an American charity of that name files with the tax office | Name of the charity |
| NPI Registry, for employers | Whether a hospital or clinic of that name exists, and its phone number | Its name, state |
| Open list of card numbers | Which bank gave out a card they sent the number of, in which country, and whether it is prepaid. Only the first eight and the last four digits are kept, and the number, its code and any password are blanked in every quote | Nothing |
| Census and Social Security name counts | How many Americans share the name, so you know what a record under it is worth | Nothing |
| Wikipedia, and IMDb when it has nothing | Whether someone well known has the name, which fake profiles borrow | Name |
| US Census address file, OpenStreetMap | Whether an address they gave exists, and what is there | Address |
| US ZIP codes, from the open library zipcodes | Whether the ZIP code of an address exists, belongs to that town, and how far that is from where they say they live | Nothing |
| Reddit archives (Arctic Shift, PullPush) | Posts on r/Scams that mention their number, email, unusual username or wallet | Those |
| Scamhaters United | Posts since 2016 with fake profiles, stolen photos, numbers and email addresses | Name, number, email, unusual username, wallet |
| Lyzem | Public Telegram groups and posts that mention them | Number, email, unusual username, wallet |
| US Bureau of Prisons (`--records`) | Whether someone of that name was in a federal prison since 1982, with age and dates | Name |
| US Justice Department (`--records`) | Whether the name is in one of 340 announcements about romance scams and money mules | Nothing |
| Texas state prisons (`--records`) | Whether someone of that name is there now, when they say they live in Texas. Race and sex are in the answer and aren't used | Name |
| VesselFinder | Whether a ship they named exists, its kind, age and flag | Ship name |
| Check digits of ship numbers (IMO), containers and air freight | Whether a number they gave can be real, and which airline's freight it is | Nothing |
| ADSBdb | Where a flight they named goes | Flight number |
| Taiwan's police, accounts abroad | 2,671 bank accounts outside Taiwan that victims were told to pay into, reported since 2020. For 1,259 of them it was a romance scam. Compared with every account in the chat, in documents or typed in. The holder can be a victim whose account is used by others, and the page says so | Nothing |
| ROR, the open register of research institutions | Whether the university, hospital or institute they say they work for exists, its real site, town and age, and whether their email address belongs to it | Name of the institution |
| Bank codes of 45 countries, from the open library schwifty | Which bank an account is at, without asking anyone | Nothing |
| openIBAN | The same for Germany, Austria, Switzerland, Belgium, the Netherlands, Luxembourg and Liechtenstein, only when that list couldn't be fetched | IBAN |
| Razorpay's list of Indian bank codes | Bank, branch and town | Bank code |
| Federal Reserve routing directory of 2018 (the last one open to everyone), a SWIFT list, UK sort codes | Which bank a number in the chat belongs to, and whether that bank stands behind money apps | Nothing |
| Position of the sun, worked out here | Whether "watching the sunset" can be true where they say they live | Nothing |
| Nager.Date | Whether "it's a public holiday here" is true in their country, and in which one it is | Country, year |
| Open-Meteo | What the weather was where they say they live, on the days they described it | Town, dates |
| US Geological Survey | Whether there was an earthquake people could feel where they say they live, when they wrote about one | Position of the town, dates |

### Photos, emails and chat

| Source | What it gives | Is told |
|---|---|---|
| OpenStreetMap | The town a photo was taken in, if the file holds a position | The position, to about a kilometre |
| StopForumSpam | Whether the internet address an email came from was reported for spam | IP address |
| ipinfo.io, Tor and VPN lists | Where an email was sent from, and whether that place means anything | IP address (the lists: nothing) |
| Fingerprints of 66,898 pictures on Scamhaters United | Whether a photo is one that scammers use. Copies differ by up to 38 of 256 points; the nearest of 5,657 unrelated portraits was 42 away, and up to 36 counts | Nothing |
| pdftotext, Tesseract | Words, addresses, numbers and links in documents | Nothing |
| File names, Facebook's hidden mark, camera clocks and serial numbers | Where a photo came from, with a link to the original when the name holds its number, and whether two cases have the same source | Nothing |
| faster-whisper with OpenAI's Whisper model (`setup --with-voice`) | What is said in voice messages, written down on this computer. It is then read like the rest of the chat | Nothing |
| Marks inside voice files | Whether the file names a voice generator such as ElevenLabs, whether it was sent as a file and not recorded in the app, and whether two cases have the same recording | Nothing |
| Times in the chat | Long answers that came quicker than anyone can type, and whole days without a pause for sleep. A shift of several people, or a program, writes like that | Nothing |
| Fingerprints of 43,000 love quotes, from the open Quotes-500K collection | Whether a message was copied from one | Nothing |
| Fingerprints of letters on Scamhaters United, and of 4,174 fraud letters from before 2008 (CLAIR collection, Dragomir Radev, CC BY 3.0) | Whether a message goes word for word like one that a scammer sent to somebody else. Bible verses, poems and quotes were taken out | Nothing |
| Word weights from the same letters, against ordinary messages from public collections (Taskmaster, Topical-Chat and Schema-Guided Dialogue of Google and Amazon, ABCD, Banking77, CLINC150, PersonaChat, the NUS and UCI collections of text messages) and office emails (the Enron collection) | Whether a message is worded like the letters scammers send about money. The messages aren't in the program, only the weights | Nothing |
| Weights of some 90 small signs, worked out from chats written for this program and the same public collections | What several messages together add up to. The chats aren't in the program. Which words scammers use was also looked up in PreScam, a collection of public reports to the Better Business Bureau (CC BY-NC 4.0), and nothing of its text is in the program | Nothing |
| Home country of mail providers such as mail.ru, rediffmail.com and yahoo.co.uk | A weak hint about where an address was opened | Nothing |
| Word lists for six languages besides English | Scam phrases, names, ages and places in Spanish, Portuguese, French, German, Italian and Dutch | Nothing |
| Payment apps and banks of 20 countries, by name | Whether money should go through an app or a bank of a country they never mentioned | Nothing |
| Check digits of UPS, USPS and postal parcel numbers | Whether a parcel number can be real | Nothing |
| Tesseract, ZBar | Watermarks, @usernames, links and QR codes in pictures, and chats from screenshots | Nothing |
| dlib (`--faces`) | Whether photos show the same person | Nothing |
| ExifTool, ffmpeg, AI markers, photo matching, chat patterns | See the README | Nothing |

## Only with your own key

| Source | Setting | What it gives | Is told |
|---|---|---|---|
| Google Cloud Vision | `GOOGLE_VISION_KEY` and `--image-search` | Web pages that use their photos, stock sites included. 1,000 photos a month free, then $3.50 per 1,000 | The photos |
| Brave Search | `BRAVE_KEY` | Pages that mention their number, email, usernames, or name and job | Those words |
| Twilio Lookup | `twilio-setup` and `--twilio` | Real line type, carrier and caller name, about 2 cents | Number |
| IPQualityScore | `IPQS_KEY` | Fraud scores for phone and email | Number, email |
| VirusTotal | `VT_API_KEY` | What security companies say about a link | Domain |
| CourtListener | `COURTLISTENER_KEY` (free) and `--records` | US federal court cases with someone of that name | Name |
| urlscan.io | `URLSCAN_KEY` (free account) | The words of the site from its newest scan, when no web archive has it | Domain |
| Chainabuse | `CHAINABUSE_KEY` | Reports about a wallet | Address |
| Claude | `ANTHROPIC_API_KEY` and `--llm` | A written review of the chat | The chat |

Google Vision, Brave Search, CourtListener and urlscan.io with a key haven't been tried with a real key yet. The Wayback Machine couldn't be reached from
where this was built, so it is made from its documentation; the second archive, Arquivo.pt, was tried. Among the free ones, Wikipedia, the French register and the Reddit archives
refused or didn't answer when they were tried, so they were built from their documentation.

## One click on the page

About 106 links under "Quick searches", for sites that don't allow automatic lookups or need a person to judge: reverse image search (Google Lens, Bing,
Yandex, TinEye, Lenso, Copyseeker, Baidu), face search (PimEyes, FaceCheck.ID, Search4faces), free US people search (TruePeopleSearch, FastPeopleSearch,
That's Them and others), Truecaller and Sync.me, court and offender records, obituaries, deepfake and AI detectors, romance-scam forums, the warning lists
of the UK, Australia and IOSCO, and where to report.

## How it is all put together

- **Within a case**: accounts are joined by links, shared links, the same picture, the same face (with `--faces`), the same bio or the same full name. Usernames, emails, numbers and
  sites found on a profile become new leads.
- **Against their story**: names, countries, time zones (chat hours, "good morning"s, email clock, camera clock, posting hours, Linktree, Calendly, Freelancer), weather, photo places and account ages are compared with
  what they told you.
- **One username is one source**, however many sites it is on, and a common one is only a note. An email address with the same name in it isn't a second one.
- **Small clues of different kinds** (the money they count in, a payment app, a number, a mail provider, a map pin) that point to one country are put together.
- **One post about a scammer** that holds two different things of theirs, such as a photo and a number, says more than two posts.
- **Between cases**: camera serial numbers, invite links, the wallets where money went next, copies of the same site, photos, numbers, emails, wallets, bank accounts, bank cards, posts about the same scammer, links, documents, sentences, accounts linked from both, numbers and emails that came up in
  either chat, and scam sites registered on the same day through the same company.

## Looked at and left out

| Source | Why |
|---|---|
| Lists of Telegram channels, and more pages with throwaway numbers | Nothing in them that would tell a scammer from anybody else |
| A copy of the FTC's call complaints as one file | The page already asks for the same complaints number by number |
| Tests that say whether a voice is made by a computer | A wrong answer would hurt an honest person, and it couldn't be measured here on real recordings |
| Face search of strangers, stolen-computer data, leaked passwords | Some paid services sell these. They harm people who did nothing |
| Bing's search feed | Ignores the quotes, so an exact number or address brings up pages that don't have it |
| Google News | The feed is only for reading news, and nobody's number or address is in the news |
| Snapchat, VSCO, Picsart, Last.fm, LibraryThing, solo.to, Weibo | Turn away programs |
| Xbox | Only a score and the games played |
| Likee, AO3, Lnk.Bio, bunq.me | No details without a browser, too busy, or no name shown |
| ScamDigger, Signal-Arnaques, scammer.info, ScamDB, delphifaq | Turn away programs, or didn't answer |
| Sweden's number register | Turns away programs. The offline list knows the companies |
| Number registers of France, Poland, Germany and Switzerland, and payment pages of bunq and monobank | Couldn't be tried yet. The offline list covers those countries |
| Romance scam letters of Aston University, and collections of made-up scam chats | On request only, or not real |
| Instagram, Facebook, Snapchat, LinkedIn | Need a login or refuse automatic lookups. Linked instead |
| Reddit's own search, Wayback Machine | Often refuse. Reddit account age and saved profile pages are still tried, and Arquivo.pt, Portugal's web archive, is asked when the Wayback Machine doesn't answer |
| Venmo, Cash App, Vimeo | Their public profile pages no longer answer |
| Roblox, Scratch | Mostly children |
| Medium, Behance, Patreon, Gab, Ko-fi, Beacons, bio.link, Goodreads, Revolut, Wise, Kik | Turn away programs, or no longer say whether an account exists |
| Discogs, MyAnimeList, Last.fm, LeetCode, Faceit, Unsplash, Poshmark, eBay | Little about a person, a key needed, or they turn away programs |
| Hudson Rock, Snusbase and other stolen-computer data | Shows what was taken from victims' computers |
| Hinge, Bumble, Match, OkCupid, Plenty of Fish, Zoosk, Badoo, Grindr, Facebook Dating | No public profiles, and searching them needs fake accounts |
| Nextdoor | Nothing is public. Everyone there is checked against a street address, so asking them to write to you on it is a fair test |
| MeetMe, Tagged, FriendFinder, Mingle2, Couchsurfing, Meetup | Didn't answer, or show nothing without an account. The username scans still cover some of them |
| Arrest logs, mugshot sites, county jails | No national list the public may search, and mugshot sites live off people who were never convicted. State courts, VINELink and the offender registry are linked |
| US campaign donations (FEC) | Would show a person's politics |
| Ahmia (dark web search) | Needs a browser now. Linked instead |
| Google Books, Goodreads and lyrics sites, for copied love messages | Over their limit, turn away programs, or would have to be sent the chat. The fingerprints do it here |
| CFPB complaints | Its search no longer looks inside the complaints |
| The photo galleries of SCARS (73,000 pictures on scammerphotos.com and romancescamsnow.com) | A small charity's own server, and its terms forbid copying. Linked instead |
| Nairaland, ArtStation, BoardGameGeek, Connecting Singles, MocoSpace, OK.ru, SlideShare, LiveJournal, PeoplePerHour, MyAnimeList | Turn away programs, or show nothing without an account |
| YouMail, Nomorobo, Unknown Phone, Who Called | Turn away programs, or no answer about the number itself |
| UK doctors and solicitors, Australian health workers, US futures brokers (NFA) | Only a form for people, or refuse programs |
| Warning list of the Philippines' SEC, dataset of Cameroonian scam reports (Stop Arnaque 237) | No site addresses, or numbers replaced by codes |
| TweetFeed, scam sites named on X | 671 that no other list has, many of them pages on shared hosts |
| Neural Scam Artist's 58,000 scam emails | Couldn't be tried yet, they are on Google Drive |
| Warning lists of Luxembourg, Sweden, Norway and Italy | No addresses in them, gone, or only a search box. The EU's list has most of them |
| Pages of scam sites as urlscan.io saved them | Only with an account now. The screenshots are open |
| Newer lists of US routing numbers | The Federal Reserve stopped publishing them in 2018 |
| Truth Social, Rumble, Bandcamp, Rate Your Music, Depop, Geocaching, Pokec | Turn away programs, or show little about a person |
| Warning lists of Germany's BaFin, the Dutch AFM, Spain's CNMV, France's ABE Info Service, New Zealand's FMA, Canada's CSA and Wisconsin's DFI | Refuse automatic downloads, or are only a search box |
| State prisons of Florida and New York, Florida and California licences | Behind a check for robots |
| GDELT news, Mojeek, Yep, Stract | Refuse, or need a key |
| emailrep.io, URIBL | Turn away programs |
| ScamSandbox | Whatever you ask it to check becomes public |
| MusicBrainz, DBpedia, for well-known people | No way to see how well known somebody is |
| Trustpilot, UK FCA, Washington DFI, Tellows, Who Called Me, ScamWarners | Turn away programs. Linked where it helps |
| 419scam.org, ScamSearch, Scamalytics, routingnumbers.info | Gone, need an account, or sold to companies only |
| StopForumSpam for usernames | Short names are all "reported" |
| FBI and Interpol wanted lists | A name on a made-up profile says nothing, and a real person with that name would look guilty |
| Tools that guess nationality, age or gender from a first name | Guesses about people from their name |
| Shodan, reverse IP lookups | Scam sites share servers with thousands of others |
| Common Crawl | Didn't answer. Certificates give the first date of a site |
| Danish company register | A few questions a day per connection |
| Have I Been Pwned | Needs a paid key for email lookups. LeakCheck gives the dates. Linked instead |
| XposedOrNot | No dates, which is the useful part |
| DeHashed, IntelX, Snusbase | Sell access to leaked passwords and private data. Not something to use on anyone |
| PimEyes, FaceCheck.ID and Clearview through code | Face recognition of strangers. PimEyes and FaceCheck.ID are linked, to use by hand on photos you were sent |
| Pipl, Spokeo, BeenVerified, Social Catfish | Paid, and no way in for one person's tool |
| PGP key servers | Almost nobody has a key, and anyone can upload one in another's name |
| FAA pilot register, CMS doctors | Refuse automatic downloads. The FAA search is linked, and NPI has the doctors |
| SEC adviser search | The same people as BrokerCheck |
| IOSCO I-SCAN (48,850 warnings from all regulators) | The key has to be requested from them. Linked instead. Worth adding if you get one |
| Australia's investor alert list | Refuses automatic lookups. Linked instead |
| AlienVault OTX | Flags too many ordinary sites |
| GoPlus phishing check for sites | Missed a site that the scam lists have |
| Quad9, DNS4EU, CIRA | Their answers can't be read from here. Five other filters do the same job |
| AdGuard, CleanBrowsing | Block adverts too, or time out often and catch little |
| Cert Spotter | Only shows current certificates, not the first one |
| ipapi.is | The free answers leave out the VPN part. The lists do that |
| Block List Project, KADhosts, RPiList | Flag ordinary sites such as Trustpilot, Binance US and Frontiers |
| Blockscout for Polygon, Base and Arbitrum | Asks for proof of being human after a few questions |
| Hagezi, Phantom and other block lists | Adverts and trackers, copies of lists already in, or no longer there |
| OpenCorporates | Needs a key. Linked instead |
| Canada's company register | Didn't answer |
| Programs that try an email address in sign-up forms, such as user-scanner | One of the dating sites then sends the person a password mail, others get a half-made account, and it gives away who is on a dating site |
| Dating site block lists such as AntiSocial UK | Closed in 2025, and real companies were on it |
| ShadowWhisperer, Infinitytec, Dandelion Sprout, IP logger lists, discord-phishing-links | Ordinary, well-known sites on them, copies of lists already in, or no longer looked after |
| Honeypot.is | Calls the real USDT a high risk |
| Wikimedia Commons, for the exact same picture | Apps change every picture they send, so it is never the exact same file |
| Iowa's and Connecticut's lists of firms by person | Changed its pages, and has home addresses |
| India's stock exchange BSE, list of fake apps and links | Complaints as investors typed them, with sec.gov and orcid.org among the sites |
| The Czech smejdb | Web shops people complained about, some of them large and real. Not about dating |
| Regulators of Kuwait, Ontario and Dubai, India's central bank, Nigeria's list of loan apps | Kuwait's 134 entries are mostly social media pages, Ontario's list only loads in a browser, Dubai's and Nigeria's have names without sites, and India's 95 are well-known brokers without a licence there |
| The list of US credit unions (NCUA) | Has no website addresses, so it can't tell a real one's site from a copy |
| Regulators of Ireland, British Columbia, Austria and Japan | The first two only show their list to a browser. Austria's feed has the newest nine warnings and Japan's file has 23 firms without a site |
| Britain's SRA, warnings about fake solicitors | The page has the newest 16, under the names of the honest lawyers who are being copied |
| Company and tax registers of Poland, Brazil and the EU (VAT) | They answer, but need a tax number, which hardly ever comes up, and Brazil's shows the owners' age group |
| mnemonic's history of site addresses | Doesn't add to what the page already says about where a site is hosted |
| An academic list of Ethereum Ponzi contracts | About 190 contracts, all of them old |
| Ukraine's list of scam numbers, the Philippines' warnings | 82 numbers, and warnings without site addresses |
