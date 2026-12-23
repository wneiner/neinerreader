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
| Bluesky, Mastodon, Keybase, Duolingo, Steam, Chess.com, Lichess, Docker Hub, Hacker News, dev.to, Codeforces, Gravatar | Age of the account, name, place, bio, picture and links, as far as each site has them | Username |
| TikTok, YouTube, SoundCloud, Linktree, about.me | The same, read from the public page | Username |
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
| RDAP and Google DNS | Age of the domain, and whether it can receive mail | Domain |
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
| MetaMask, ScamSniffer, PhishDestroy, Jarelllama, Global Anti-Scam Org, DurableNapkin, Crypto Scam Feed, Spam404, Polkadot, CryptoScamDB | Ten scam lists run by volunteers. One is a caution, two or more are serious | Nothing |

### Crypto wallets

| Source | What it gives | Is told |
|---|---|---|
| US sanctions list (OFAC) | Bitcoin, Ethereum, Tron, USDT and USDC addresses it is illegal to pay | Nothing |
| ScamSniffer and MyEtherWallet lists | Known scam wallets | Nothing |
| GoPlus | Links to phishing, theft, laundering and blackmail (Ethereum, Tron) | Address |
| Blockchair, mempool.space, TronGrid, Blockscout, TON API | Activity, balance, age and public labels | Address |
| web3.bio | A name registered for the wallet, and accounts tied to it | Address |

### Their story

| Source | What it gives | Is told |
|---|---|---|
| NPI Registry | US doctors, nurses and other health workers | Name, state |
| FINRA BrokerCheck | US brokers and advisers | Name |
| Licence registers of Colorado, Connecticut, Delaware, Illinois, Texas (trades) and Washington (health) | Licence, status, town and first year | Name |
| New York attorney register | Lawyers registered in New York | Name |
| ORCID, OpenAlex | Published research and where they work | Name |
| Company registers of New York, Texas, Colorado and Connecticut, and GLEIF | Whether their employer exists, and since when | Company name |

### Photos, emails and chat

| Source | What it gives | Is told |
|---|---|---|
| OpenStreetMap | The town a photo was taken in, if the file holds a position | The position, to about a kilometre |
| ipinfo.io, Tor and VPN lists | Where an email was sent from, and whether that place means anything | IP address (the lists: nothing) |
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

Google Vision and Brave Search haven't been tried with a real key yet.

## One click on the page

About 100 links under "Quick searches", for sites that don't allow automatic lookups or need a person to judge: reverse image search (Google Lens, Bing,
Yandex, TinEye, Lenso, Copyseeker, Baidu), face search (PimEyes, FaceCheck.ID, Search4faces), free US people search (TruePeopleSearch, FastPeopleSearch,
That's Them and others), Truecaller and Sync.me, court and offender records, obituaries, deepfake and AI detectors, romance-scam forums, the warning lists
of the UK, Australia and IOSCO, and where to report.

## How it is all put together

- **Within a case**: accounts are joined by links, shared links, the same picture, the same bio or the same full name. Usernames, emails, numbers and
  sites found on a profile become new leads.
- **Against their story**: names, countries, time zones (chat hours, email clock, Linktree), photo places and account ages are compared with
  what they told you.
- **Between cases**: photos, numbers, emails, wallets, bank accounts, links, documents, sentences, accounts linked from both, numbers and emails that came up in
  either chat, and scam sites registered on the same day through the same company.

## Looked at and left out

| Source | Why |
|---|---|
| Instagram, Facebook, Snapchat, Threads, LinkedIn | Need a login or refuse automatic lookups. Linked instead |
| Reddit's own search, Wayback Machine | Often refuse. Reddit account age and saved profile pages are still tried |
| Venmo, Cash App, Vimeo | Their public profile pages no longer answer |
| Pinterest, Roblox, Discogs, MyAnimeList | Little about a person, a key needed, or no stable answers |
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
