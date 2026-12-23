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
| Bluesky, Mastodon, Keybase, Duolingo, Steam, Chess.com, Lichess, Docker Hub, Hacker News, dev.to, Codeforces, Gravatar, Freelancer, Calendly, HackerRank, Mixcloud, Dailymotion, Wattpad, Minds, eToro, Vivino, Speedrun, Trello, Substack, Hugging Face, iNaturalist | Age of the account, name, place, bio, picture and links, as far as each site has them | Username |
| TikTok, YouTube, SoundCloud, Linktree, about.me, Pinterest | The same, read from the public page | Username |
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
| Microsoft sign-in page | The company name behind a business address that uses Microsoft 365 | Domain |
| Holehe (`--email-probe`) | Which sites it is registered on. The checks that would send them a message are off | Email |

### Phone

| Source | What it gives | Is told |
|---|---|---|
| phonenumbers | Whether it is valid, its type, region and time zone | Nothing |
| FTC Do Not Call complaints, through USA Caller Lookup | How many people complained, since when and about what (US numbers) | Number |
| FCC complaints | The same from the other US authority | Number |
| Local Calling Guide | Which phone company got that block of numbers, and whether it supplies app numbers | First six digits |
| Throwaway number list | Whether it is one of the public numbers anyone can read messages on | Nothing |

### Links they sent

| Source | What it gives | Is told |
|---|---|---|
| RDAP | When the site was registered and through whom | Domain |
| crt.sh | The first security certificate, for endings that publish no dates | Domain |
| Cloudflare safety filter | Whether it is blocked as malware or phishing | Site name |
| urlscan.io | Earlier scans and the page title | Domain |
| Google DNS, ipinfo.io | Where it is hosted | Site name, IP address |
| California DFPI, CFTC and SEC | Official warnings | Nothing |
| CERT Polska, Singapore's MAS, Hong Kong's HKMA | Official warnings. The first is a national list of dangerous sites, the second unlicensed investment firms, the third fake bank sites | Nothing |
| Artists Against 419 | Fake banks, couriers and companies, listed by volunteers since 2003 | Site name |
| FDIC | Whether a site that calls itself a bank is the address of an insured US bank | Nothing |
| urlscan.io again | Other sites with exactly the same page title, since scam sites are sold as kits, and what others marked it as | Page title |
| Discord, Telegram, WhatsApp | What an invite link leads to: name, size and age of the group | Invite code |
| App Store, Google Play | Who made an app, since when, and how many people use it | App ID |
| PayPal.Me | Whose name is on the page they want you to pay | Page name |
| MetaMask, ScamSniffer, PhishDestroy, Jarelllama, Global Anti-Scam Org, DurableNapkin, Crypto Scam Feed, Spam404, OpenPhish, Polkadot, CryptoScamDB | Eleven scam lists run by volunteers. One is a caution, two or more are serious | Nothing |

### Crypto wallets

| Source | What it gives | Is told |
|---|---|---|
| US sanctions list (OFAC) | Bitcoin, Ethereum, Tron, USDT and USDC addresses it is illegal to pay | Nothing |
| ScamSniffer and MyEtherWallet lists | Known scam wallets | Nothing |
| GoPlus | Links to phishing, theft, laundering and blackmail (Ethereum, Tron) | Address |
| Blockchair, mempool.space, TronGrid, Blockscout, TON API | Activity, balance, age and public labels | Address |
| Tether's own contract | Whether the wallet is frozen, which happens when police or a court ask | Address |
| TronGrid and Blockscout transfers, Tronscan labels, a public copy of Etherscan's labels | How many people paid in, and where the money went next. When it reached an exchange, that exchange can tell the police who owns the account | Address, and the first few it paid |
| WalletExplorer | Which exchange a Bitcoin address belongs to, or the one the money went to | Address |
| Solana's public node, XRPScan, Litecoin Space | Balance, age and owner of Solana, XRP and Litecoin wallets | Address |
| web3.bio | A name registered for the wallet, and accounts tied to it | Address |

### Their story

| Source | What it gives | Is told |
|---|---|---|
| NPI Registry | US doctors, nurses and other health workers | Name, state |
| FINRA BrokerCheck | US brokers and advisers | Name |
| Licence registers of Colorado, Connecticut, Delaware, Illinois, Texas (trades) and Washington (health) | Licence, status, town and first year | Name |
| New York attorney register | Lawyers registered in New York | Name |
| ORCID, OpenAlex | Published research and where they work | Name |
| Company registers of New York, Texas, Colorado, Connecticut, Norway, Finland, Czechia and France, and GLEIF | Whether their employer exists, and since when | Company name |
| Census and Social Security name counts | How many Americans share the name, so you know what a record under it is worth | Nothing |
| Wikipedia | Whether someone well known has the name, which fake profiles borrow | Name |
| US Census address file, OpenStreetMap | Whether an address they gave exists, and what is there | Address |
| Reddit archives (Arctic Shift, PullPush) | Posts on r/Scams that mention their number, email, unusual username or wallet | Those |
| openIBAN, bank codes | Which bank an account is at (Germany, Austria, Switzerland, Belgium, Netherlands, Luxembourg, UK, Ireland) | IBAN |
| Open-Meteo | What the weather was where they say they live, on the days they described it | Town, dates |

### Photos, emails and chat

| Source | What it gives | Is told |
|---|---|---|
| OpenStreetMap | The town a photo was taken in, if the file holds a position | The position, to about a kilometre |
| StopForumSpam | Whether the internet address an email came from was reported for spam | IP address |
| ipinfo.io, Tor and VPN lists | Where an email was sent from, and whether that place means anything | IP address (the lists: nothing) |
| File names, Facebook's hidden mark, camera clocks and serial numbers | Where a photo came from, and whether two cases have the same source | Nothing |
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
| Chainabuse | `CHAINABUSE_KEY` | Reports about a wallet | Address |
| Claude | `ANTHROPIC_API_KEY` and `--llm` | A written review of the chat | The chat |

Google Vision and Brave Search haven't been tried with a real key yet. Among the free ones, Wikipedia, the French register and the Reddit archives
refused or didn't answer when they were tried, so they were built from their documentation.

## One click on the page

About 100 links under "Quick searches", for sites that don't allow automatic lookups or need a person to judge: reverse image search (Google Lens, Bing,
Yandex, TinEye, Lenso, Copyseeker, Baidu), face search (PimEyes, FaceCheck.ID, Search4faces), free US people search (TruePeopleSearch, FastPeopleSearch,
That's Them and others), Truecaller and Sync.me, court and offender records, obituaries, deepfake and AI detectors, romance-scam forums, the warning lists
of the UK, Australia and IOSCO, and where to report.

## How it is all put together

- **Within a case**: accounts are joined by links, shared links, the same picture, the same face (with `--faces`), the same bio or the same full name. Usernames, emails, numbers and
  sites found on a profile become new leads.
- **Against their story**: names, countries, time zones (chat hours, "good morning"s, email clock, camera clock, posting hours, Linktree, Calendly, Freelancer), weather, photo places and account ages are compared with
  what they told you.
- **One username is one source**, however many sites it is on, and a common one is only a note.
- **Between cases**: camera serial numbers, invite links, the wallets where money went next, copies of the same site, photos, numbers, emails, wallets, bank accounts, links, documents, sentences, accounts linked from both, numbers and emails that came up in
  either chat, and scam sites registered on the same day through the same company.

## Looked at and left out

| Source | Why |
|---|---|
| Instagram, Facebook, Snapchat, Threads, LinkedIn | Need a login or refuse automatic lookups. Linked instead |
| Reddit's own search, Wayback Machine | Often refuse. Reddit account age and saved profile pages are still tried |
| Venmo, Cash App, Vimeo | Their public profile pages no longer answer |
| Roblox, Scratch | Mostly children |
| Discogs, MyAnimeList, Last.fm, LeetCode, Faceit, Unsplash, Poshmark, eBay | Little about a person, a key needed, or they turn away programs |
| Hudson Rock, Snusbase and other stolen-computer data | Shows what was taken from victims' computers |
| Tinder, Hinge and Bumble themselves | No public profiles, and searching them needs fake accounts |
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
| Quad9 | Its answers can't be read from here. Cloudflare's filter does the same job |
| Cert Spotter | Only shows current certificates, not the first one |
| ipapi.is | The free answers leave out the VPN part. The lists do that |
| Hagezi, Phantom and other block lists | Adverts and trackers, copies of lists already in, or no longer there |
| OpenCorporates, UK Companies House | Need a key. Linked instead |
