# catfish-check

A free, local take on the useful parts of Social Catfish for WSL (or any Debian/Ubuntu Linux).
You give it what you know about a dating profile, and it runs the public checks and builds a
one-page HTML dashboard with a red-flag score. An overview page lists every case you've checked
and flags any that share photos, phone numbers, emails or usernames.

![All cases overview](screenshots/overview.png)

It only looks at public information. It doesn't log in anywhere, scrape behind logins, or
contact the person. Use it on profiles that are talking to you, not to track people down.

## What it does

| Check | How | Cost |
|---|---|---|
| Username footprint | Sherlock + Maigret, several handles per case, optional spelling variants | Free |
| Photo metadata | ExifTool (camera, dates, GPS, editing software) | Free |
| AI-generated photos | IPTC/C2PA markers, generator names, Stable Diffusion settings, StyleGAN sizes; optional local detector model | Free |
| Mirrored copies | Flipped version of every photo, since scammers mirror stolen pictures | Free |
| Reverse image search | Google Lens, Bing, Yandex, TinEye buttons per photo | Free, one click each |
| Phone | Offline: validity, type, region. With `--twilio`: real line type (VoIP), carrier, caller name | Free / ~$0.02 |
| Email services | Holehe, password-reset modules disabled | Free, opt-in |
| Cross-case matching | Same photo (even resized, re-saved or mirrored), phone, email, handle or profile URL | Free |
| Evidence | SHA-256 of every image and result file | Free |

Reverse image search can't be fully automated without scraping Google, so each photo gets
buttons instead. Clicking one opens the search site and copies the photo's Windows path to your
clipboard. Paste it into the site's upload dialog. For images you pass with `--image-url`, the
buttons search that URL directly.

## Install (WSL)

In an Ubuntu WSL terminal, from this folder:

```bash
chmod +x catfish-check.sh
./catfish-check.sh setup              # core tools
./catfish-check.sh setup --with-ai    # optional: also the local AI detector (~1 GB)
./catfish-check.sh twilio-setup       # optional: Twilio Lookup credentials
./catfish-check.sh doctor             # shows what's installed
```

Open a new terminal after setup so `~/.local/bin` is on your PATH.

### Twilio Lookup (optional)

Offline analysis can't tell VoIP from mobile for US and Canadian numbers. Twilio can. Sign up at
twilio.com (trial credit covers a lot of lookups), copy the Account SID and Auth Token from the
console, and run `twilio-setup`. They're saved to `~/.config/catfish-check/twilio.env`, readable
only by you, and passed to curl via stdin so they never show in the process list. Each `--twilio`
lookup costs about $0.008 for line type plus $0.01 for caller name.

## Use

```bash
./catfish-check.sh run --case "hinge-mark" \
  --username mark.w.drilling --username markw_rig99 --variants \
  --phone "+1 415 555 0132" --twilio \
  --email someone@gmail.com --email-probe \
  --name "Mark Williams" --location "Houston, TX" --platform Hinge \
  --images 'C:\Users\you\Downloads\mark-pics' --ai-model
```

Every flag except `--case` is optional. Windows paths work for `--images`. When it finishes, the
dashboard opens in your Windows browser. Maigret takes a few minutes per handle; add `--quick`
to skip it. `--variants` adds up to six spellings per handle (swapped `.`/`_`/`-`, dropped
trailing digits) and runs them through Sherlock only.

```bash
./catfish-check.sh compare              # rebuild everything and open the all-cases overview
./catfish-check.sh list                 # your cases
./catfish-check.sh open hinge-mark      # reopen a dashboard
./catfish-check.sh report hinge-mark    # rebuild one case (or --all)
```

Running `run` again on the same case adds to it. New images and handles are added, other flags
overwrite old values, and saved identifiers are reused. Each run also cross-checks the case
against all your others and refreshes any case it matches.

## The case dashboard

![Case dashboard](screenshots/case.png)

- **Matches with your other cases**: shown at the top when any evidence is shared.
- **Photos**: original and mirrored side by side, EXIF, warnings, an AI-generated check, search
  buttons, and a result picker. Marking a photo "found under a different name" ticks that item on
  the scorecard.
- **Username footprint**: every hit, which tool found it, and which handle. Chips filter by handle.
  Star the accounts that really look like the same person.
- **Email / Phone**: services the email is registered on; phone type, carrier, and the Twilio
  line type and caller name, with a warning if the caller name doesn't match the claimed name.
- **Red-flag score**: a weighted checklist. Items the tool detected (AI photos, VoIP, linked
  cases) show as suggestions. You tick them yourself. The score is a reason to slow down, not proof.
- **Notes**, **Export review** (JSON), **Print / PDF**.

## The overview

`overview.html` in your cases folder shows every case on one page, with scores, VoIP and AI
badges, a connection map of the cases that share evidence, and a list of exactly what they share.
Scores come from each dashboard's checklist, stored in your browser. Chrome and Edge share that
storage between local files. Firefox may not, so scores can show "Not scored" there.

## How the checks work

- **Photo matching** uses a 256-bit difference hash of each photo and its mirror image, so
  resized, recompressed and flipped copies still match. Different photos of similar poses don't.
- **AI markers** are strong when present (an IPTC `trainedAlgorithmicMedia` tag, a generator
  name, Stable Diffusion settings in a PNG). Dating apps and social sites strip them, so "none
  found" proves nothing.
- **The detector model** (`--ai-model`, default `Organika/sdxl-detector`; set `CATFISH_AI_MODEL`
  to try another Hugging Face image classifier) is a weak signal. Detectors miss newer generators
  and sometimes flag heavily filtered real photos.

## Files

```
~/catfish-cases/
  overview.html          all cases
  <case>/
    case.json            what you entered
    dashboard.html       open this
    images/              copies of the photos (+ flipped/)
    results/             raw tool output, runlog.jsonl, index.json (for cross-checks)
    evidence/sha256.txt  hashes of everything above
```

Set `CATFISH_HOME` to keep cases elsewhere. Case folders are created with `chmod 700`.

## Limits

- No free tool finds a real name, address or relatives from a username or number. That data is
  what paid people-search sites sell. Twilio's caller name is the closest thing, and it's often
  empty for prepaid and VoIP numbers.
- Username matches are only leads. Many people share handles.
- Most apps strip EXIF and AI markers, so missing metadata is normal.
- A live video call is still the best single test.
