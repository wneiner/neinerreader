#!/usr/bin/env bash
# catfish-check: free, consent-based dating-profile verification toolkit for WSL / Linux.
#
#   ./catfish-check.sh                   guided mode: answers a few questions, then runs the check
#   ./catfish-check.sh app               the same from a page in your browser: drop in photos, paste the chat
#   ./catfish-check.sh setup [--with-ai] install the tools (run this once)
#   ./catfish-check.sh run NAME [flags]  check a profile, or add to a case you already have
#   ./catfish-check.sh demo              see a finished, made-up example (no setup or internet needed)
#   ./catfish-check.sh open NAME         open a case dashboard in your browser
#   ./catfish-check.sh compare           cross-check every case and open the overview page
#   ./catfish-check.sh list              list cases
#   ./catfish-check.sh delete NAME       permanently delete a case and everything in it
#   ./catfish-check.sh report NAME|--all rebuild dashboards from saved results
#   ./catfish-check.sh reader            set up and test the second reader: a language model on this PC that reads the chat (optional, free)
#   ./catfish-check.sh update            get the newest version of this program
#   ./catfish-check.sh twilio-setup      save Twilio Lookup credentials (optional, about 2 cents a check)
#   ./catfish-check.sh doctor            show what is installed
#   ./catfish-check.sh check-sources     ask every source something with a known answer, to see which still tell the truth
#   ./catfish-check.sh problem NAME      which checks worked, with nothing private in it, to paste when asking for help
#
# Only checks public information. It never logs in, never scrapes behind a login,
# and never sends anything to the person being checked.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASES_HOME="${CATFISH_HOME:-$HOME/catfish-cases}"
TOOLS_HOME="${CATFISH_TOOLS:-$HOME/.local/share/catfish-check}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}/catfish-check"
VENV="$TOOLS_HOME/venv"
SELF="./$(basename "$0")"
export PATH="$HOME/.local/bin:$PATH"

c_bold=$'\e[1m'; c_dim=$'\e[2m'; c_red=$'\e[31m'; c_green=$'\e[32m'; c_yellow=$'\e[33m'; c_off=$'\e[0m'
[[ -t 1 ]] || { c_bold=; c_dim=; c_red=; c_green=; c_yellow=; c_off=; }

info()  { printf '%s==>%s %s\n' "$c_bold" "$c_off" "$*"; }
ok()    { printf '  %s✓%s %s\n' "$c_green" "$c_off" "$*"; }
warn()  { printf '  %s!%s %s\n' "$c_yellow" "$c_off" "$*" >&2; }
die()   { printf '%serror:%s %s\n' "$c_red" "$c_off" "$*" >&2; exit 1; }
have()  { command -v "$1" >/dev/null 2>&1; }

# Being on the PATH isn't enough: a Python upgrade leaves these tools installed but unable to start.
runs() { timeout 60 "$1" --help >/dev/null 2>&1; }

is_wsl() { grep -qi microsoft /proc/version 2>/dev/null; }

# Tool versions whose output format the parsers were checked against.
PINNED_TOOLS="sherlock-project==0.16.2 maigret==0.6.7 holehe==1.61 socialscan==2.0.1"
PINNED_ANTHROPIC="anthropic==2.24.0"
PINNED_VOICE="faster-whisper==1.2.1 numpy>=2.2,<3"
PINNED_FACES="dlib-bin==20.0.1.post1 face_recognition_models==0.3.0 numpy>=2.2,<3"

RUN_FLAGS="--case --username --variants --email --phone --region --name --location --platform --profile-url --images
--image-url --occupation --employer --address --their-timezone --my-timezone --link --wallet --iban --document --mrz --video
--email-headers --chat --chat-image --chat-them --chat-me --llm --offline --email-probe --twilio --image-search --faces --records --ai-model --quick --refresh --remove --no-open"

usage() {
  sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
  cat <<'EOF'

The basics (everything is optional except the case name):
  --username U         their handle (repeat for more than one)
  --phone P            their phone number, with country code if you know it (+14155550123)
  --email E            their email address
  --name "N"           the name they gave you
  --location "L"       where they say they live ("Houston, TX" or "Paris, France")
  --images PATH        a photo or a folder of photos (Windows paths like C:\... work)
  --chat FILE          exported chat (WhatsApp .txt, Telegram result.json)

See every option:  ./catfish-check.sh run --help
EOF
}

usage_run() {
  cat <<'EOF'
./catfish-check.sh run NAME [flags]      NAME is what you want to call this check, e.g. hinge-mark.
Running it again with the same NAME adds to the case and keeps earlier results.

Who they say they are
  --name "N"           the name they gave you
  --location "L"       where they say they live ("Houston, TX" or "Paris, France")
  --occupation "JOB"   job they claim (doctor, pilot, army, oil rig engineer, broker...)
  --employer "CO"      company or organisation they say they work for
  --address "A"        street address they gave you, to see whether it exists and what is there
  --platform P         where you met (Hinge, Tinder, Instagram...)
  --profile-url URL    public profile link
  --their-timezone TZ  their time zone, as an IANA name (America/Chicago)

How you reach them
  --username U         their handle (repeatable)
  --variants           also check close spellings of each handle
  --phone P            phone number, ideally with country code (+14155550123)
  --region CC          country to assume for numbers without one (default: US)
  --email E            email address

What they sent you
  --images PATH        photo or folder of photos (repeatable; Windows paths work)
  --image-url URL      public image URL (repeatable)
  --video FILE         video; frames are extracted and treated as photos (repeatable)
  --chat FILE          exported chat (WhatsApp .txt or .zip, Telegram result.json, messages.html or
                       the folder, Instagram or Facebook message_1.json, Android SMS Backup & Restore
                       .xml), or a text file you typed or
                       pasted, with each message starting with "Me:" or their name and a colon
  --chat-image PATH    screenshot of the chat, or a folder of them, for apps with no export
                       (repeatable; read on this computer, oldest first)
  --chat-them NAME     their name as it appears in the chat export
  --chat-me NAME       your name as it appears in the chat export
  --my-timezone TZ     time zone of the device that exported the chat (default: this computer's)
  --link URL           a link they sent (repeatable). It is never opened
  --wallet ADDR        crypto address they gave you (repeatable)
  --iban IBAN          bank account they gave you (repeatable)
  --document FILE      PDF, Word file or image of a document they sent (repeatable)
  --mrz "L1|L2"        the two code lines at the bottom of a passport photo page
  --email-headers FILE raw headers or .eml of an email they sent you

Extra checks
  --twilio             real line type and caller name for the phone (about 2 cents; needs twilio-setup)
  --email-probe        which sites the email is registered on (Holehe; password-reset checks disabled)
  --faces              compare the faces in the photos with each other and with the profile
                       pictures found, on this computer (needs setup --with-faces)
  --records            federal prison records and Justice Department romance scam cases under
                       their name (US). Leads only: many people share a name
  --image-search       find other web pages with their photos (sends the photos to Google; needs
                       GOOGLE_VISION_KEY; the first 1,000 a month are free)
  --ai-model           local AI-image detector (needs setup --with-ai)
  --llm                have Claude review the chat (sends it to Anthropic; needs ANTHROPIC_API_KEY)

Speed and control
  --quick              skip Maigret and the language model on this PC (much faster, fewer sites)
  --remove VALUE       take a mistyped username, link, phone, email... out of the case
  --refresh            redo the username and email scans even if nothing changed
  --offline            look nothing up in the extra checks; answers from earlier runs are used
  --no-open            don't open the dashboard when finished

Environment: CATFISH_HOME (cases folder), CATFISH_TOOLS (tool install folder),
             CATFISH_AI_MODEL, TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN,
             IPQS_KEY, VT_API_KEY, CHAINABUSE_KEY, ANTHROPIC_API_KEY, GOOGLE_VISION_KEY,
             URLSCAN_KEY (reads the saved page of a site they sent),
             BRAVE_KEY (web searches for their number, email and usernames),
             COURTLISTENER_KEY (federal court cases, with --records). All optional
EOF
}

# ---------------------------------------------------------------- setup

cmd_setup() {
  local with_ai=0 with_faces=0 with_voice=0 opt
  for opt in "$@"; do
    case "$opt" in
      -h|--help|help) echo "$SELF setup [--with-ai] [--with-faces] [--with-voice]   installs the tools (needs sudo). --with-ai adds the AI image detector (about 1 GB), --with-faces the face comparison (about 150 MB), --with-voice writes down voice messages (about 850 MB)."; return ;;
      --with-ai) with_ai=1 ;;
      --with-faces) with_faces=1 ;;
      --with-voice) with_voice=1 ;;
      "") ;;
      *) die "unknown option for setup: $opt (try: $SELF setup --help)" ;;
    esac
  done

  info "Installing system packages (needs sudo)"
  have apt-get || die "setup needs a Debian or Ubuntu system (apt-get wasn't found)"
  mkdir -p "$TOOLS_HOME"
  local log="$TOOLS_HOME/setup.log"; : >"$log"
  sudo -v || die "setup needs your Linux password to install packages"
  sudo apt-get update -qq >>"$log" 2>&1 || { tail -n 5 "$log" >&2; die "couldn't refresh the package list. Check your internet connection, then run setup again (full log: $log)"; }
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv python3-pip pipx \
    libimage-exiftool-perl jq ca-certificates curl ffmpeg tzdata tesseract-ocr zbar-tools poppler-utils >>"$log" 2>&1 || { tail -n 5 "$log" >&2; die "installing packages failed (full log: $log)"; }
  if is_wsl && ! have wslview; then
    sudo apt-get install -y -qq wslu >/dev/null 2>&1 || warn "wslu not installed; will fall back to explorer.exe"
  fi
  ok "system packages"

  pipx ensurepath >/dev/null 2>&1 || true
  local pkg name installed
  installed="$(pipx list --short 2>/dev/null)"
  for pkg in $PINNED_TOOLS; do
    name="${pkg%%==*}"
    if grep -qx "$name ${pkg##*==}" <<<"$installed" && runs "${name%-project}"; then
      ok "$name ${pkg##*==} already installed"
      continue
    fi
    info "Installing $name ${pkg##*==}"
    if pipx install --force "$pkg" >>"$log" 2>&1 && runs "${name%-project}"; then
      ok "$name"
    else
      warn "$name failed to install; that check will be skipped (details in $log)"
    fi
  done

  info "Creating helper venv at $VENV"
  [[ -d "$VENV" ]] && ! runs "$VENV/bin/python" && rm -rf "$VENV"   # left behind by an older Python
  python3 -m venv "$VENV" || die "could not create venv"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r "$SCRIPT_DIR/requirements.txt" || die "installing pillow and phonenumbers failed"
  ok "pillow + phonenumbers"
  "$VENV/bin/pip" install -q "$PINNED_ANTHROPIC" && ok "anthropic (for --llm)" || warn "anthropic package not installed; --llm will be unavailable"

  if (( with_ai )); then
    info "Installing CPU PyTorch + transformers for --ai-model (about 1 GB)"
    "$VENV/bin/pip" install -q torch --index-url https://download.pytorch.org/whl/cpu \
      && "$VENV/bin/pip" install -q transformers \
      && ok "AI detector dependencies" \
      || warn "AI detector install failed; --ai-model will be skipped"
  fi

  if (( with_faces )); then
    info "Installing the face comparison for --faces (about 150 MB)"
    # shellcheck disable=SC2086
    "$VENV/bin/pip" install -q $PINNED_FACES && ok "face comparison" || warn "face comparison install failed; --faces will be skipped"
  fi

  if (( with_voice )); then
    info "Installing what listens to voice messages (about 850 MB with its model)"
    # shellcheck disable=SC2086
    if "$VENV/bin/pip" install -q $PINNED_VOICE && "$VENV/bin/python" "$SCRIPT_DIR/voices.py" --get-model 2>>"$log"; then ok "voice messages"; else warn "voice messages: install failed; they will only be counted (details in $log)"; fi
  fi

  echo
  cmd_doctor
  echo
  info "Done. Start a check in your browser:"
  echo "    $SELF app"
  echo "  or by answering questions here:"
  echo "    $SELF"
  reader_there || echo "  Optional: a language model on this PC that reads the chat too. Set it up with: $SELF reader"
}

has_faces() { [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c "import dlib, numpy, importlib.util as u; raise SystemExit(u.find_spec('face_recognition_models') is None)" 2>/dev/null; }

cmd_doctor() {
  info "Tool check"
  local t
  for t in sherlock maigret holehe socialscan exiftool ffmpeg tesseract zbarimg pdftotext jq curl python3; do
    if ! have "$t"; then warn "$t missing (run setup)"
    elif [[ " sherlock maigret holehe socialscan " == *" $t "* ]] && ! runs "$t"; then warn "$t is installed but doesn't start (run setup again to repair it)"
    else ok "$t"; fi
  done
  if [[ ! -x "$VENV/bin/python" ]]; then warn "helper venv missing (run setup)"
  elif ! "$VENV/bin/python" -c "import PIL, phonenumbers" 2>/dev/null; then warn "helper venv is damaged (run setup again to repair it)"
  else ok "helper venv"; fi
  if [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c "import transformers, torch" 2>/dev/null; then
    ok "AI detector model support"
  else
    warn "AI detector model not installed (optional: setup --with-ai)"
  fi
  if has_faces; then ok "face comparison"; else warn "Face comparison not installed (optional: setup --with-faces)"; fi
  if [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c "import faster_whisper" 2>/dev/null; then ok "voice messages"; else warn "Voice messages are only counted (optional: setup --with-voice writes them down)"; fi
  local reader_state
  if reader_state="$(python3 "$SCRIPT_DIR/reader.py" 2>/dev/null)"; then ok "language model for the chat ($reader_state)"; else warn "No language model to read the chat (optional: $SELF reader). ${reader_state%%. *}"; fi
  if load_twilio 2>/dev/null; then ok "Twilio credentials"; else warn "Twilio not configured (optional: twilio-setup)"; fi
  local k
  for k in ANTHROPIC_API_KEY GOOGLE_VISION_KEY BRAVE_KEY URLSCAN_KEY IPQS_KEY VT_API_KEY CHAINABUSE_KEY; do
    [[ -n "${!k:-}" ]] && ok "$k set"
  done
  if is_wsl; then ok "WSL detected"; fi
  return 0
}

yes_please() {   # yes_please "question": only a clear yes counts, and without a terminal the answer is no
  local answer=""
  [[ -t 0 || -n "${CATFISH_ASK_STDIN:-}" ]] || { warn "$1 Run this in a terminal to answer."; return 1; }
  read -r -p "  $1 [y/N] " answer || true
  [[ "$answer" =~ ^[Yy] ]]
}

reader_there() { READER_SAYS="$(python3 "$SCRIPT_DIR/reader.py" 2>/dev/null)"; }   # 0 ready, 3 Ollama doesn't answer, 4 no model, 5 a setting is wrong

start_ollama() {   # without its cloud part, which would only ask ollama.com for lists of models
  mkdir -p "$TOOLS_HOME"
  OLLAMA_NO_CLOUD=1 nohup ollama serve >"$TOOLS_HOME/ollama.log" 2>&1 </dev/null 9>&- &   # 9: without the lock of the case
  disown
  local until=$(( SECONDS + 20 ))
  while (( SECONDS < until )); do reader_there; (( $? == 3 )) || return 0; sleep 0.5; done
  return 1
}

# The second reader, from nothing to a test. Every step that installs or downloads something asks first.
cmd_reader() {
  case "${1:-}" in
    -h|--help) echo "$SELF reader   set up and test the language model on this PC that reads the chat. It asks before it installs or downloads anything. Nothing about a chat leaves this PC."; return ;;
    "") ;;
    *) die "unknown option for reader: $1" ;;
  esac
  have python3 || die "python3 is missing. Run: $SELF setup"
  local state=0
  info "A second reader for the chat, on this PC"
  reader_there || state=$?
  (( state == 5 )) && die "$READER_SAYS"
  if (( state == 3 )); then
    [[ -z "${CATFISH_READER_URL:-}" ]] || die "nobody answers at CATFISH_READER_URL ($CATFISH_READER_URL). Start Ollama there, or remove that setting to use this PC"
    if ! have ollama; then
      echo "  It needs Ollama, a free program that runs language models. Installing it takes about 2 GB of disk and your Linux password."
      is_wsl && have ollama.exe && echo "  You have Ollama on Windows, but it only listens to Windows. A second one in here is the easy way. The README says how to open the other one."
      echo "  This is what runs: curl -fsSL https://ollama.com/install.sh | sh"
      yes_please "Install Ollama now?" || { echo "  Nothing was installed."; return 1; }
      if ! have zstd; then   # its installer stops without this
        info "Installing zstd, which the installer needs"
        sudo apt-get install -y -qq zstd || die "zstd could not be installed. Try: sudo apt-get update"
      fi
      local script; script="$(mktemp)"
      curl -fsSL --max-time 60 https://ollama.com/install.sh -o "$script" || { rm -f "$script"; die "ollama.com could not be reached"; }
      sh "$script" || { rm -f "$script"; die "the installation of Ollama didn't finish. What it said is above"; }
      rm -f "$script"
      hash -r
      have ollama || die "Ollama was installed but isn't found. Open a new terminal and run this again"
    fi
    state=0; reader_there || state=$?
    if (( state == 3 )); then
      info "Starting Ollama"
      start_ollama || die "Ollama doesn't start. See $TOOLS_HOME/ollama.log"
      state=0; reader_there || state=$?
    fi
  fi
  (( state == 0 || state == 4 )) || die "${READER_SAYS:-the second reader could not be checked}"
  ok "Ollama is running"
  if (( state == 4 )); then
    echo "  The model is Qwen3 4B, free to use (Apache 2.0). It takes 2.5 GB of disk and about 4 GB of memory while it reads."
    yes_please "Download it now?" || { echo "  Nothing was downloaded."; return 1; }
    python3 "$SCRIPT_DIR/reader.py" --get || die "the model could not be fetched. The reason is above"
    echo
  fi
  ok "the model is there"
  info "A test with two invented chats. The first answer can take a minute or two"
  python3 "$SCRIPT_DIR/reader.py" --try || return 1
  mkdir -p "$TOOLS_HOME" && : >"$TOOLS_HOME/reader-on"
  ok "It works. From now on every check with a chat asks it by itself"
  echo "  For a case you already have: $SELF run NAME"
  echo "  To remove the model: ollama rm hf.co/Qwen/Qwen3-4B-GGUF:Q4_K_M"
}

# The newest version. Only for a copy that came with git; cases and settings are in other folders and stay as they are.
cmd_update() {
  case "${1:-}" in
    -h|--help) echo "$SELF update   get the newest version of this program. Your cases aren't touched."; return ;;
    "") ;;
    *) die "unknown option for update: $1" ;;
  esac
  local how="Download the folder again and put it over this one. Your cases are in $CASES_HOME and stay."
  have git && git -C "$SCRIPT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "this copy didn't come with git, so it can't update itself. $how"
  git -C "$SCRIPT_DIR" ls-files --error-unmatch -- "$(basename "${BASH_SOURCE[0]}")" >/dev/null 2>&1 || die "this copy lies in a folder that git knows, but isn't part of it, so it can't update itself. $how"
  local before after news
  before="$(git -C "$SCRIPT_DIR" rev-parse HEAD)" || die "this copy has no history, so it can't update itself. $how"
  git -C "$SCRIPT_DIR" rev-parse '@{upstream}' >/dev/null 2>&1 || die "git doesn't know where this copy came from (branch $(git -C "$SCRIPT_DIR" branch --show-current)), so there is nothing to compare it with. $how"
  if [[ -n "$(git -C "$SCRIPT_DIR" status --porcelain --untracked-files=no -- "$SCRIPT_DIR")" ]]; then
    git -C "$SCRIPT_DIR" status --short --untracked-files=no -- "$SCRIPT_DIR"
    die "these files were changed on this PC. Nothing was updated, so that your changes aren't lost"
  fi
  info "Looking for a newer version"
  git -C "$SCRIPT_DIR" pull --ff-only --quiet || die "the update didn't work. What git said is above. Nothing was changed"
  after="$(git -C "$SCRIPT_DIR" rev-parse HEAD)"
  if [[ "$before" == "$after" ]]; then ok "You have the newest version"; return; fi
  news="$(git -C "$SCRIPT_DIR" log --format='    %s' -12 "$before..$after" -- "$SCRIPT_DIR")"
  if [[ -z "$news" ]]; then ok "Nothing new in this program. Only other folders changed"; return; fi
  ok "Updated. What is new:"
  printf '%s\n' "$news"
  if [[ -n "$(git -C "$SCRIPT_DIR" log --format=%h "$before..$after" -G '^PINNED_|apt-get install' -- "$SCRIPT_DIR/catfish-check.sh" "$SCRIPT_DIR/requirements.txt")" ]]; then
    warn "The tools changed too. Run: $SELF setup"
  fi
  echo "  To see your old cases the new way: $SELF report --all"
}

cmd_twilio_setup() {
  info "Twilio Lookup setup"
  echo "  Create a free account at twilio.com, then copy the Account SID and Auth Token"
  echo "  from the console home page. Each lookup costs about 2 cents."
  local sid token
  read -r -p "  Account SID: " sid
  read -r -s -p "  Auth Token (hidden): " token; echo
  [[ "$sid" =~ ^AC[0-9a-fA-F]{32}$ ]] || die "that doesn't look like an Account SID (AC followed by 32 letters and digits)"
  [[ -n "$token" ]] || die "empty token"
  mkdir -p "$CONFIG_HOME"; chmod 700 "$CONFIG_HOME"
  ( umask 077; printf 'TWILIO_ACCOUNT_SID=%s\nTWILIO_AUTH_TOKEN=%s\n' "$sid" "$token" >"$CONFIG_HOME/twilio.env" )
  ok "saved to $CONFIG_HOME/twilio.env (readable only by you)"
}

# Sets TW_SID / TW_TOKEN from the environment or the saved file. Returns 1 if missing.
load_twilio() {
  TW_SID="${TWILIO_ACCOUNT_SID:-}"; TW_TOKEN="${TWILIO_AUTH_TOKEN:-}"
  if [[ -z "$TW_SID" || -z "$TW_TOKEN" ]] && [[ -f "$CONFIG_HOME/twilio.env" ]]; then
    local k v
    while IFS='=' read -r k v; do
      case "$k" in
        TWILIO_ACCOUNT_SID) TW_SID="$v" ;;
        TWILIO_AUTH_TOKEN) TW_TOKEN="$v" ;;
      esac
    done <"$CONFIG_HOME/twilio.env"
  fi
  [[ -n "$TW_SID" && -n "$TW_TOKEN" ]]
}

# ---------------------------------------------------------------- helpers

slugify() {
  local s
  # Leading dots are dropped too, so a name can never mean "." or ".." (the folder above).
  s="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9._-]+/-/g; s/^[-.]+|-+$//g')"
  # Names in other alphabets get a stable folder name; the page still shows the name as typed.
  if [[ -z "$s" ]]; then
    [[ "$1" =~ ^[[:space:][:punct:]]*$ ]] && die "that name has no letters or digits in it: $1"
    s="case-$(printf '%s' "$1" | sha256sum | cut -c1-8)"
  fi
  # "Anna (Tinder)" and "Olga (Tinder)" in Russian letters both come down to "tinder", so what was left out goes into the name as a short code.
  if [[ "$s" != case-???????? ]] && LC_ALL=C grep -q '[^ -~]' <<<"$1" && [[ "$(jq -r '.title // ""' "$CASES_HOME/$s/case.json" 2>/dev/null)" != "$1" ]]; then
    s="$s-$(printf '%s' "$1" | sha256sum | cut -c1-8)"
  fi
  # Folder names have a length limit, and overview.html is the page listing every case.
  if (( ${#s} > 100 )) && [[ ! -d "$CASES_HOME/$s" ]]; then s="${s:0:90}-$(printf '%s' "$1" | sha256sum | cut -c1-8)"; fi
  [[ "$s" == overview.html ]] && s="overview"
  printf '%s' "$s"
}

# Accept Windows paths (C:\Users\me\Pictures) as well as Linux ones.
to_linux_path() {
  local p="$1"
  p="${p%\"}"; p="${p#\"}"
  if [[ "$p" =~ ^([A-Za-z]:[\\/]|\\\\) ]] && have wslpath; then
    wslpath -u "$p" 2>/dev/null || printf '%s' "$p"
  else
    printf '%s' "${p/#\~/$HOME}"
  fi
}

# Spelling variants scammers rotate through: swapped separators, dropped digits.
username_variants() {
  local u="$1" base sep
  base="$(printf '%s' "$u" | sed -E 's/[0-9]+$//')"
  {
    [[ -n "$base" && "$base" != "$u" ]] && printf '%s\n' "$base"
    if [[ "$u" =~ [._-] ]]; then
      for sep in "." "_" "-" ""; do printf '%s\n' "$(printf '%s' "$base" | sed -E "s/[._-]+/$sep/g")"; done
    fi
  } | awk -v u="$u" 'length($0) > 2 && $0 != u && $0 !~ /^[-.]/' | sort -u | head -n 6
}

# The closest real flag to a mistyped one.
suggest_flag() {
  python3 - "$1" $RUN_FLAGS <<'PY' 2>/dev/null
import difflib, sys
m = difflib.get_close_matches(sys.argv[1], sys.argv[2:], n=1, cutoff=0.6)
print(m[0] if m else "")
PY
}

LOG_FILE=""
log_run() { # tool status seconds detail
  jq -cn --arg tool "$1" --arg status "$2" --argjson seconds "$3" --arg detail "$4" \
    --arg at "$(date -Is)" '{tool:$tool,status:$status,seconds:$seconds,detail:$detail,at:$at}' >>"$LOG_FILE"
}

fmt_secs() { local s=$1; if (( s >= 60 )); then printf '%dm %02ds' $((s / 60)) $((s % 60)); else printf '%ds' "$s"; fi; }

# run_step LABEL LOGFILE cmd...  Runs in the background with a live elapsed-time line.
run_step() {
  local label="$1" out="$2"; shift 2
  local start pid rc elapsed last=0
  start=$(date +%s)
  "$@" >>"$out" 2>&1 &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    elapsed=$(( $(date +%s) - start ))
    if [[ -t 1 ]]; then
      printf '\r  %s… %s  %s(safe to leave running)%s ' "$label" "$(fmt_secs "$elapsed")" "$c_dim" "$c_off"
    elif (( elapsed - last >= 30 )); then
      last=$elapsed
      printf '  %s… still working (%s)\n' "$label" "$(fmt_secs "$elapsed")"
    fi
    sleep 0.2
  done
  wait "$pid"; rc=$?
  elapsed=$(( $(date +%s) - start ))
  [[ -t 1 ]] && printf '\r\e[K'
  if (( rc == 0 )); then
    ok "$label ($(fmt_secs "$elapsed"))"
  else
    warn "$label stopped with an error (details in ${out#"$CASE_DIR"/})"
  fi
  STEP_RC=$rc; STEP_SECS=$elapsed
  return 0
}

# How many site checks a tool got a real answer to. 0 means it was blocked everywhere, so its result isn't kept.
answered() { "$(report_python)" "$SCRIPT_DIR/dashboard.py" --answered "$1" "$2" 2>/dev/null || echo 0; }

# Holehe ends with an error code even when it worked, so success means "it wrote its results file".
run_holehe() {
  cd "$1" || return 1
  holehe "$2" --only-used --no-color --no-clear -NP -C
  compgen -G "holehe_*_results.csv" >/dev/null
}

# Sherlock downloads its site list on every run and gives up if that site is down. It ships with an older copy, so use that.
run_sherlock() {
  # --print-all: without it the results leave out sites that blocked the check, and a blocked scan looks complete.
  local -a cmd=(sherlock "$1" --csv --print-all --folderoutput "$2" --no-color --timeout 15)
  "${cmd[@]}" && return 0
  grep -q "attempting to access data file" "$2/$1.log" 2>/dev/null || return 1
  echo "Site list download failed. Using the list that came with Sherlock."
  "${cmd[@]}" --local
}

run_whatsmyname() { "$(report_python)" "$SCRIPT_DIR/whatsmyname.py" "$1" "$2"; }   # comes with this program

run_maigret() { maigret "$1" -J simple --folderoutput "$2" --no-progressbar --no-recursion --timeout 15; }

# Some sites say "yes" to any username. A nonsense one nobody can have shows which, about once a week.
DECOY_DAYS=7
nonsense_name() { python3 -c 'import random; print("zqxjkv" + "".join(random.SystemRandom().choice("bcdfghjkmnpqrstvwxz") for _ in range(8)))'; }
decoy_scan() { # TOOL. Writes decoy.json if any site answered.
  local tool="$1" keep="$TOOLS_HOME/decoy/$1" work="$TOOLS_HOME/decoy/.work-$1-$BASHPID" name
  local dir="$work/$1"   # its own folder, so two checks running at once don't delete each other's files
  name="$(nonsense_name)" || return 1
  [[ $tool == holehe ]] && name="$name@gmail.com"
  mkdir -p "$dir" "$keep"
  if [[ $tool == holehe ]]; then ( run_holehe "$dir" "$name" ) >"$dir/$name.log" 2>&1; else "run_$tool" "$name" "$dir" >"$dir/$name.log" 2>&1; fi
  "$(report_python)" "$SCRIPT_DIR/dashboard.py" --always-yes "$work" "$tool" "$name" >"$dir/decoy.json" 2>/dev/null || { rm -rf -- "$work"; return 1; }
  # Mostly blocked: use what it did learn, but look again next time instead of in a week.
  (( $(answered "$work" "$tool" "$name") > 0 )) || touch -d "30 days ago" "$dir/decoy.json"
  mv -f "$dir/decoy.json" "$keep/decoy.json"
  rm -rf -- "$work"
}
decoy_fresh() { [[ -n "$(find "$TOOLS_HOME/decoy/$1/decoy.json" -mtime "-$DECOY_DAYS" 2>/dev/null)" ]]; }

# scan_handles TOOL LABEL MINUTES HANDLE...  Uses R, refresh, skipped and done_steps from cmd_run.
scan_handles() {
  local tool="$1" label="$2" mins="$3" u i=0 errs=0 blocked=0 kept=0 f good t0; shift 3
  local dir="$R/$tool"; local -a todo=()
  if [[ $tool != whatsmyname ]] && ! have "$tool"; then
    skipped+=("$label isn't installed; run setup"); log_run "$tool" skipped 0 "not installed"; return
  fi
  mkdir -p "$dir"; touch "$dir/.handles"
  decoy_fresh "$tool" && cp "$TOOLS_HOME/decoy/$tool/decoy.json" "$dir/decoy.json"
  # While a finished scan is redone, the earlier result waits in .old. It comes back if the new one fails, is blocked or is stopped.
  if [[ -d "$dir/.old" ]]; then mv -f "$dir/.old"/* "$dir/" 2>/dev/null; rm -rf -- "$dir/.old"; fi
  local before; before="$(<"$dir/.handles")"
  (( refresh )) && : >"$dir/.handles"
  for u in "$@"; do grep -qxF -- "$u" "$dir/.handles" || todo+=("$u"); done
  if (( ! ${#todo[@]} )); then ok "$label: nothing new to scan, reusing earlier results (--refresh redoes them)"; return; fi
  info "$label: checking ${#todo[@]} handle(s). About $(( ${#todo[@]} * mins )) minute$( (( ${#todo[@]} * mins == 1 )) || echo s)."
  t0=$(date +%s)
  local decoy=""
  if ! decoy_fresh "$tool"; then decoy_scan "$tool" 9>&- & decoy=$!; fi   # alongside the first handle, so it costs little time
  for u in "${todo[@]}"; do
    ((i++))
    good=0; grep -qxF -- "$u" <<<"$before" && good=1
    for f in "$u.csv" "report_${u}_simple.json" "$u.log"; do
      if (( good )) && [[ -f "$dir/$f" ]]; then mkdir -p "$dir/.old"; mv -f "$dir/$f" "$dir/.old/"; else rm -f "$dir/$f"; fi
    done
    : >"$dir/$u.log"
    run_step "$label $i/${#todo[@]} @$u" "$dir/$u.log" "run_$tool" "$u" "$dir"
    if (( STEP_RC == 0 && $(answered "$R" "$tool" "$u") > 0 )); then
      printf '%s\n' "$u" >>"$dir/.handles"
    else
      if (( good )); then mv -f "$dir/.old"/* "$dir/"; printf '%s\n' "$u" >>"$dir/.handles"; ((kept++)); elif (( STEP_RC != 0 )); then ((errs++)); else ((blocked++)); fi
    fi
    rm -rf -- "$dir/.old"
  done
  if [[ -n "$decoy" ]]; then
    kill -0 "$decoy" 2>/dev/null && run_step "Finding sites that say yes to any name" "$dir/decoy.log" tail --pid="$decoy" -f /dev/null
    wait "$decoy" && cp "$TOOLS_HOME/decoy/$tool/decoy.json" "$dir/decoy.json"
    rm -f "$dir/decoy.log"
  fi
  log_run "$tool" "$( (( errs + blocked + kept )) && echo error || echo ok)" "$(( $(date +%s) - t0 ))" "${#todo[@]} handle(s), $errs failed, $(( blocked + kept )) blocked"
  (( kept )) && skipped+=("$label didn't get through for $kept handle(s), so the earlier result was kept")
  (( errs )) && skipped+=("$label failed for $errs handle(s); details in results/$tool. It will be tried again next time")
  (( blocked )) && skipped+=("$label was blocked by most sites for $blocked handle(s). It will be tried again next time")
  done_steps+=("$tool scan")
}

# The handle in what someone typed or pasted: "@bob", "bob" or "https://instagram.com/bob/reels". Empty if it can't be one.
clean_username() {
  local u="$1" first rest host
  u="${u#"${u%%[![:space:]]*}"}"; u="${u%"${u##*[![:space:]]}"}"
  [[ "$u" =~ ^(.*[^[:space:]])[[:space:]]+\([^\)]*\)$ ]] && u="${BASH_REMATCH[1]}"                       # bob (instagram)
  [[ "$u" =~ ^[A-Za-z][A-Za-z\ ]{0,20}:[[:space:]]*([^/[:space:]].*)$ ]] && u="${BASH_REMATCH[1]}"       # IG: @bob
  u="${u%%[,;]}"
  if [[ "$u" == *://* || "$u" == www.* || "$u" == */* && "$u" == *.*/* && "$u" != ..* ]]; then
    u="${u#*://}"; u="${u%%\?*}"; u="${u%%#*}"
    host="${u%%/*}"; host="${host,,}"; host="${host#www.}"; rest=""
    [[ "$u" == */* ]] && rest="${u#*/}"
    case "$host" in
      wa.me|*.whatsapp.com|discord.gg|discord.com|signal.me|signal.group|*.zoom.us|meet.google.com|maps.*|goo.gl|*.goo.gl|bit.ly) return 0 ;;   # a number, an invitation or a short link
      open.tumblr.com|m.*) ;;
      *.tumblr.com|*.wordpress.com|*.substack.com|*.blogspot.com|*.livejournal.com|*.deviantart.com|*.bandcamp.com|*.carrd.co)   # bob.tumblr.com
        printf '%s' "${host%%.*}"; return 0 ;;
    esac
    [[ -n "$rest" ]] || return 0            # only a site, no profile
    first="${rest%%/*}"
    case "${first,,}" in
      people) [[ "$host" == *facebook.com ]] && return 0 ;;&   # facebook.com/people/Mark-Webb/1000: that is a name, and the page has no username
      in|user|users|u|profile|profiles|people|add|stories|s|c|id)   # linkedin.com/in/bob, reddit.com/user/bob, snapchat.com/add/bob
        [[ "$rest" == */* ]] || return 0
        rest="${rest#*/}"; first="${rest%%/*}" ;;
      p|reel|reels|explore|posts|post|watch|groups|status|share|photo|photos|video|videos|hashtag|search|login|channel|artist|album|track|playlist|pin|board|marketplace|company|school|jobs|i|t|r|embed|live|shorts|events|pages|home|feed|joinchat|invite) return 0 ;;   # a post or a page, not a person
    esac
    u="$first"
  fi
  while [[ "$u" == [@$]* ]]; do u="${u:1}"; done
  [[ "$u" =~ ^(.+)#[0-9]{4}$ ]] && u="${BASH_REMATCH[1]}"   # how Discord names used to end
  [[ "$u" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$ && "$u" != *.php && "$u" != *..* ]] && printf '%s' "$u"
}
# Words that people type around a username: "IG:", "(instagram)", "and".
no_username() { [[ "$1" =~ ^([A-Za-z]+:|\([^\)]*\)|and|or|\&|/|,|;|-|\||@)$ ]]; }
page_link() { [[ "$1" =~ ^(https?://)?([A-Za-z0-9-]+\.)+[A-Za-z]{2,}/. ]]; }
valid_email() { [[ "$1" =~ ^[A-Za-z0-9_][^@[:space:]]*@[^@[:space:]/]+\.[^@[:space:]/]+$ ]]; }
valid_phone() { (( $(printf '%s' "$1" | tr -cd '0-9' | wc -c) >= 7 )); }

# keep_file SOURCE FOLDER  Copies without ever overwriting or dropping a different file of the same name.
# Returns 1 when that exact file is already there, and 2 when it couldn't be saved, for example on a full disk.
keep_file() {
  local name dest tag
  name="${3:-$(basename -- "$1")}"
  # Names from old zip files can hold bytes no web page can show, and some are too long to add an ending to.
  name="$(printf '%s' "$name" | iconv -c -f UTF-8 -t UTF-8 2>/dev/null | tr -d '\000-\037\177')"
  if (( $(printf '%s' "$name" | wc -c) > 200 )); then
    tag="$(printf '%s' "$name" | sha256sum | cut -c1-6)"
    local end="${name##*.}"; [[ "$end" =~ ^[A-Za-z0-9]{1,8}$ ]] && end=".$end" || end=""
    name="$(printf '%s' "$name" | head -c 100 | iconv -c -f UTF-8 -t UTF-8 2>/dev/null)-$tag$end"
  fi
  [[ -n "$name" && "$name" != .* ]] || name="file${name}"
  # The tool's own names for pictures it found and frames it took. A photo they sent doesn't get to pass for one, because fewer checks run on those.
  [[ "$name" =~ ^(found|video)- ]] && name="sent-$name"
  dest="$2/$name"
  [[ -e "$dest" ]] && cmp -s -- "$1" "$dest" && return 1
  if [[ -e "$dest" ]]; then
    tag="$(sha256sum <"$1" | cut -c1-6)"
    if [[ "$name" == *.* ]]; then dest="$2/${name%.*}-$tag.${name##*.}"; else dest="$2/$name-$tag"; fi
    [[ -e "$dest" ]] && return 1
  fi
  if cp -- "$1" "$2/.saving.$$" && mv -- "$2/.saving.$$" "$dest"; then return 0; fi   # never half a photo under its own name
  rm -f -- "$2/.saving.$$"
  skipped+=("couldn't be saved, so it isn't in the case: $1. Check that the disk isn't full")
  return 2
}

# set_aside FILE  The chat or email a case had is evidence. A new one never erases it.
set_aside() {
  [[ -s "$1" ]] || { rm -f -- "$1"; return 0; }
  local dir="${1%/*}/earlier" base="${1##*/}" to
  mkdir -p "$dir"
  to="$dir/${base%.*}-$(date -r "$1" +%Y%m%d-%H%M%S).${base##*.}"
  [[ -e "$to" ]] && ! cmp -s -- "$1" "$to" && to="${to%.*}-$(sha256sum <"$1" | cut -c1-6).${base##*.}"
  mv -- "$1" "$to" && ASIDE="$to"
}

# new_chat KIND  Puts input/.new-chat in place, if there is anything in it to read. The earlier chat is kept in input/earlier.
new_chat() {
  local dir="$CASE_DIR/input" old n
  ASIDE=""
  old="$(compgen -G "$dir/chat.*" | head -1 || true)"
  if [[ -n "$old" ]] && cmp -s -- "$old" "$dir/.new-chat"; then rm -f -- "$dir/.new-chat"; return 0; fi
  [[ -n "$old" ]] && set_aside "$old"
  mv -- "$dir/.new-chat" "$dir/chat.$1"
  [[ -n "$ASIDE" ]] || return 0
  n="$("$PY" -c 'import sys
sys.path.insert(0, sys.argv[1])
import chat
try:
    print(len(chat.load_chat(sys.argv[2])[1]))
except chat.SeveralPeople:
    print(1)
except Exception:
    print(0)' "$SCRIPT_DIR" "$CASE_DIR" 2>/dev/null)"
  if [[ "$n" == 0 ]]; then
    rm -f -- "$dir/chat.$1"; mv -- "$ASIDE" "$old"
    skipped+=("no messages could be read in the new chat, so the earlier one was kept")
    return 0
  fi
  warn "This case had a chat already. The new one is used now, and the earlier one is kept: $ASIDE"
}

# What kind of photo a file is: "same" if its name already says so, the right ending if its first bytes do, or nothing.
photo_type() {
  local head
  case "${1,,}" in *.jpg|*.jpeg|*.png|*.webp|*.gif|*.heic|*.avif|*.bmp) echo same; return ;; esac
  head="$(head -c 12 -- "$1" 2>/dev/null | od -An -tx1 | tr -d ' \n')"
  case "$head" in
    ffd8ff*) echo jpg ;; 89504e47*) echo png ;; 47494638*) echo gif ;; 52494646????????57454250) echo webp ;;
    ????????6674797061766966) echo avif ;;
    ????????66747970686569?? | ????????667479706d696631) echo heic ;;
  esac
}

report_python() {
  if [[ -x "$VENV/bin/python" ]]; then echo "$VENV/bin/python"; else echo python3; fi
}

open_file() {
  exec 9>&-   # release the case lock, or the browser would hold it
  local f="$1"
  if is_wsl; then
    if have wslview; then wslview "$f" >/dev/null 2>&1 && return; fi
    if have explorer.exe; then explorer.exe "$(wslpath -w "$f")" >/dev/null 2>&1; return 0; fi
  fi
  if have xdg-open; then xdg-open "$f" >/dev/null 2>&1 & return; fi
  echo "Open this file in your browser: $f"
}

json_array() { printf '%s\n' "$@" | jq -R . | jq -sc 'map(select(length>0))'; }

# ---------------------------------------------------------------- guided mode

ask() { # ask VAR "question" ["hint"]
  local __var="$1" answer
  printf '%s%s%s' "$c_bold" "$2" "$c_off"
  [[ -n "${3:-}" ]] && printf ' %s(%s)%s' "$c_dim" "$3" "$c_off"
  printf '\n  > '
  IFS= read -r answer || answer=""
  printf -v "$__var" '%s' "$answer"
}

# ask_checked VAR CHECK "what was wrong" "question" ["hint"]  Asks again until the answer passes or is left empty.
ask_checked() {
  local __out="$1" check="$2" problem="$3" tries=0; shift 3
  while :; do
    ask "$__out" "$@"
    [[ -z "${!__out}" ]] && return
    "$check" "${!__out}" && return
    echo "  $problem Try again, or press Enter to skip."
    (( ++tries >= 5 )) && { printf -v "$__out" ''; return; }
  done
}
ok_usernames() { local -a w; local x; read -ra w <<<"$1"; for x in "${w[@]}"; do no_username "$x" || page_link "$x" || [[ -n "$(clean_username "$x")" ]] || return 1; done; }
ok_path() { [[ -e "$(to_linux_path "$1")" ]]; }
ok_file() { [[ -f "$(to_linux_path "$1")" ]]; }

cmd_wizard() {
  [[ -t 0 ]] || { usage; return; }
  if [[ ! -x "$VENV/bin/python" ]] && ! have sherlock; then
    echo "The tools aren't installed yet. Run this first (it takes a few minutes):"
    echo "    $SELF setup"
    echo "Or look at a finished example first, no setup needed:"
    echo "    $SELF demo"
    return 1
  fi
  echo "${c_bold}Let's check a profile.${c_off} Answer what you can and press Enter to skip the rest."
  echo "Nothing is sent to the person you're checking."
  echo
  local name="" title user phone email loc job photos chat
  local -a args=()
  ask title "What do you want to call this check?" "for example: mark from hinge"
  [[ -n "$title" ]] || title="check-$(date +%Y%m%d-%H%M)"
  if [[ -f "$CASES_HOME/$(slugify "$title")/case.json" ]]; then
    echo "  You already have a case with that name. New details will be added to it."
  fi
  ask name "What name did they give you?"
  ask_checked user ok_usernames "That doesn't look like a handle." "Their username or handle?" "without the @; separate several with spaces"
  ask_checked phone valid_phone "That's too short for a phone number." "Their phone number?" "with country code if you know it, like +1 415 555 0132"
  ask_checked email valid_email "That doesn't look like an email address." "Their email address?"
  ask loc "Where do they say they live?" "like Houston, TX or Paris, France"
  ask job "What job do they say they have?"
  ask_checked photos ok_path "I can't find that folder or file." "Folder with the photos they sent, or one photo file?" "you can paste a Windows path"
  ask_checked chat ok_file "I can't find that file." "Exported chat file?" "WhatsApp: More, Export chat. Hinge or Tinder: copy it into a text file, each message starting with Me: or their name:"
  args=(--case "$title")
  [[ -n "$name" ]] && args+=(--name "$name")
  local u; local -a handles; read -ra handles <<<"$user"
  for u in "${handles[@]+"${handles[@]}"}"; do args+=(--username "$u"); done
  [[ -n "$phone" ]] && args+=(--phone "$phone")
  [[ -n "$email" ]] && args+=(--email "$email")
  [[ -n "$loc" ]] && args+=(--location "$loc")
  [[ -n "$job" ]] && args+=(--occupation "$job")
  [[ -n "$photos" ]] && args+=(--images "$photos")
  [[ -n "$chat" ]] && args+=(--chat "$chat")
  echo
  echo "${c_dim}To repeat this later without the questions:${c_off}"
  printf '    %s run' "$SELF"; printf ' %q' "${args[@]}"; echo; echo
  cmd_run "${args[@]}"
}

# ---------------------------------------------------------------- run

cmd_run() {
  local case_name="" email="" phone="" region="" name="" location="" platform=""
  local profile_url="" email_probe=0 quick=0 no_open=0 variants=0 twilio=0 image_search=0 ai_model=0 u="" refresh=0
  local occupation="" employer="" their_tz="" my_tz="" mrz="" address="" faces=0 records=0 headers_file="" chat_file="" chat_them="" chat_me="" llm=0 offline=0
  local -a images=() chat_images=() image_urls=() usernames=() links=() wallets=() ibans=() documents=() videos=() removals=() skipped=() done_steps=()

  # A flag that takes a value must be followed by one.
  need() { [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || die "$1 needs a value after it. See: $SELF run --help"; }
  once() { [[ -z "$2" ]] || warn "$1 was given twice; using the last one"; }

  if (( $# )) && [[ "$1" != -* ]]; then case_name="$1"; shift; fi   # "run hinge-mark ..." works too
  while (($#)); do
    case "$1" in
      --case) need "$@"; case_name="$2"; shift 2 ;;
      --username) need "$@"
        if no_username "$2"; then shift 2; continue; fi
        u="$(clean_username "$2")"
        if [[ -z "$u" ]] && page_link "$2"; then   # a link to a page without a username, like facebook.com/profile.php?id=1000
          warn "there is no username in $2, so usernames weren't searched for it. The link itself is kept"
          if [[ -z "$profile_url" ]]; then profile_url="$2"; else links+=("$2"); fi
          shift 2; continue
        fi
        [[ -n "$u" ]] || die "\"$2\" can't be used as a username. Use only the handle, like mark_w99, or paste the profile link"
        usernames+=("$u"); shift 2 ;;
      --remove) need "$@"; removals+=("$2"); shift 2 ;;
      --variants) variants=1; shift ;;
      --email) need "$@"; once "$1" "$email"; email="$2"; shift 2 ;;
      --phone) need "$@"; once "$1" "$phone"; phone="$2"; shift 2 ;;
      --region) need "$@"; region="${2^^}"
        case "$region" in UK) region=GB ;; USA) region=US ;; esac
        python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from common import COUNTRY, MORE_COUNTRIES; sys.exit(sys.argv[2] not in COUNTRY and sys.argv[2] not in MORE_COUNTRIES)' "$SCRIPT_DIR" "$region" \
          || die "\"$2\" isn't a country code. Use two letters, like US, GB, DE or NG"
        shift 2 ;;
      --name) need "$@"; name="$2"; shift 2 ;;
      --location) need "$@"; location="$2"; shift 2 ;;
      --platform) need "$@"; platform="$2"; shift 2 ;;
      --profile-url) need "$@"; profile_url="$2"; shift 2 ;;
      --images) need "$@"; images+=("$2"); shift 2 ;;
      --image-url) need "$@"; image_urls+=("$2"); shift 2 ;;
      --occupation) need "$@"; occupation="$2"; shift 2 ;;
      --employer) need "$@"; employer="$2"; shift 2 ;;
      --address) need "$@"; address="$2"; shift 2 ;;
      --their-timezone) need "$@"; their_tz="$2"; shift 2 ;;
      --my-timezone) need "$@"; my_tz="$2"; shift 2 ;;
      --link) need "$@"; links+=("$2"); shift 2 ;;
      --wallet) need "$@"; wallets+=("$2"); shift 2 ;;
      --iban) need "$@"; ibans+=("$2"); shift 2 ;;
      --document) need "$@"; documents+=("$2"); shift 2 ;;
      --video) need "$@"; videos+=("$2"); shift 2 ;;
      --mrz) need "$@"; mrz="$2"; shift 2 ;;
      --email-headers) need "$@"; headers_file="$2"; shift 2 ;;
      --chat) need "$@"; chat_file="$2"; shift 2 ;;
      --chat-image) need "$@"; chat_images+=("$2"); shift 2 ;;
      --faces) faces=1; shift ;;
      --records) records=1; shift ;;
      --chat-them) need "$@"; chat_them="$2"; shift 2 ;;
      --chat-me) need "$@"; chat_me="$2"; shift 2 ;;
      --llm) llm=1; shift ;;
      --offline) offline=1; shift ;;
      --email-probe) email_probe=1; shift ;;
      --twilio) twilio=1; shift ;;
      --image-search) image_search=1; shift ;;
      --ai-model) ai_model=1; shift ;;
      --quick) quick=1; shift ;;
      --refresh) refresh=1; shift ;;
      --no-open) no_open=1; shift ;;
      -h|--help) usage_run; return 0 ;;
      --*) local guess; guess="$(suggest_flag "$1")"
           die "unknown option: $1${guess:+. Did you mean $guess?} (all options: $SELF run --help)" ;;
      *) die "didn't expect \"$1\" here. Values with spaces need quotes, like --name \"Mark Williams\"" ;;
    esac
  done
  if [[ -z "$case_name" ]]; then
    if [[ -t 0 ]]; then cmd_wizard; return; fi
    die "give the check a name, for example: $SELF run hinge-mark --username someuser"
  fi

  local PY; PY="$(report_python)"
  if [[ ! -x "$VENV/bin/python" ]] && ! have sherlock && ! have maigret; then
    die "the tools aren't installed yet. Run this first: $SELF setup"
  fi

  # Catch typos before any long step starts.
  if [[ -n "$chat_file" ]] && (( ${#chat_images[@]} )); then die "give either an exported chat (--chat) or screenshots of it (--chat-image), not both. The export is better"; fi
  if [[ -n "$email" ]] && ! valid_email "$email"; then
    die "\"$email\" doesn't look like an email address"
  fi
  if [[ -n "$phone" ]] && ! valid_phone "$phone"; then
    die "\"$phone\" is too short to be a phone number. Include the area code, and the country code if you know it"
  fi
  local z
  for z in "$their_tz" "$my_tz"; do
    [[ -z "$z" ]] && continue
    "$PY" -c 'import sys, zoneinfo; zoneinfo.ZoneInfo(sys.argv[1])' "$z" 2>/dev/null \
      || die "\"$z\" isn't a time zone name. Use the form Region/City, for example America/Chicago, Europe/London or Africa/Lagos"
  done
  if (( twilio )) && ! load_twilio; then
    die "--twilio needs credentials. Run this once: $SELF twilio-setup"
  fi
  if (( llm )) && [[ -z "${ANTHROPIC_API_KEY:-}${ANTHROPIC_AUTH_TOKEN:-}" ]]; then
    warn "--llm needs ANTHROPIC_API_KEY to be set; the review will be skipped if no credentials are found"
  fi

  local slug; slug="$(slugify "$case_name")" || exit 1
  CASE_DIR="$CASES_HOME/$slug"
  local is_new=1; [[ -f "$CASE_DIR/case.json" ]] && is_new=0
  if (( ! is_new )) && ! jq -e 'type == "object"' "$CASE_DIR/case.json" >/dev/null 2>&1; then
    die "the details file of this case is damaged: $CASE_DIR/case.json
       Your photos and results are still there. Rename that file and run this again to start its details over"
  fi
  umask 077   # chats, photos and passport details: for this user only
  mkdir -p "$CASE_DIR"/{images,results,evidence,documents,input} || die "couldn't create the case folder $CASE_DIR. Check that the disk isn't full and that you can write there"
  chmod 700 "$CASES_HOME" "$CASE_DIR" 2>/dev/null || true
  if have flock; then
    { : >>"$CASE_DIR/.lock"; } 2>/dev/null || die "can't write in $CASE_DIR. Check who owns that folder, and that the disk isn't read-only"
    exec 9>"$CASE_DIR/.lock"
    flock -n 9 || die "this case is already being checked in another window. Wait for that to finish"
  fi
  LOG_FILE="$CASE_DIR/results/runlog.jsonl"
  local R="$CASE_DIR/results"

  if (( is_new )); then info "New case: $slug"; else info "Adding to case: $(jq -r '.title // .id' "$CASE_DIR/case.json") (earlier results are kept)"; fi

  # Variants are generated now so they're saved with the case.
  local -a gen=()
  if (( variants )); then
    local v
    for u in "${usernames[@]+"${usernames[@]}"}"; do
      while IFS= read -r v; do [[ -n "$v" ]] && gen+=("$v"); done < <(username_variants "$u")
    done
  fi

  # Merge inputs into case.json (only overwrite fields given on this run).
  local new
  new="$(jq -n --arg id "$slug" --arg title "$case_name" --arg email "$email" \
    --arg phone "$phone" --arg region "$region" --arg name "$name" --arg location "$location" \
    --arg platform "$platform" --arg profile_url "$profile_url" --arg now "$(date -Is)" \
    --arg occupation "$occupation" --arg employer "$employer" --arg address "$address" --arg their_timezone "$their_tz" --arg my_timezone "$my_tz" \
    --arg mrz "$mrz" --arg chat_them "$chat_them" --arg chat_me "$chat_me" \
    --argjson image_urls "$(json_array "${image_urls[@]+"${image_urls[@]}"}")" \
    --argjson usernames "$(json_array "${usernames[@]+"${usernames[@]}"}")" \
    --argjson variants "$(json_array "${gen[@]+"${gen[@]}"}")" \
    --argjson links "$(json_array "${links[@]+"${links[@]}"}")" \
    --argjson wallets "$(json_array "${wallets[@]+"${wallets[@]}"}")" \
    --argjson ibans "$(json_array "${ibans[@]+"${ibans[@]}"}")" --argjson records "$records" \
    '{id:$id,title:$title,email:$email,phone:$phone,region:$region,name:$name,location:$location,
      platform:$platform,profile_url:$profile_url,image_urls:$image_urls,usernames:$usernames,
      variants:$variants,occupation:$occupation,employer:$employer,address:$address,their_timezone:$their_timezone,
      my_timezone:$my_timezone,mrz:$mrz,chat_them:$chat_them,chat_me:$chat_me,links:$links,
      wallets:$wallets,ibans:$ibans,records:($records == 1),updated:$now}
     | with_entries(select(.value != "" and .value != [] and .value != false))')"
  if (( ! is_new )); then
    jq --argjson n "$new" '
      . as $o
      | (($o.usernames // []) + (if ($o.username // "") != "" then [$o.username] else [] end)) as $old_users
      | ($o * $n)
      | del(.username)
      | .title = ($o.title // $n.title)
      | .image_urls = ((($o.image_urls // []) + ($n.image_urls // [])) | unique)
      | .links = ((($o.links // []) + ($n.links // [])) | unique)
      | .wallets = ((($o.wallets // []) + ($n.wallets // [])) | unique)
      | .ibans = ((($o.ibans // []) + ($n.ibans // [])) | unique)
      | .usernames = (($old_users + ($n.usernames // [])) | unique)
      | .variants = (((($o.variants // []) + ($n.variants // [])) | unique) - .usernames)' \
      "$CASE_DIR/case.json" >"$CASE_DIR/case.json.tmp"
  else
    jq --arg now "$(date -Is)" '. + {created:$now} | .variants = ((.variants // []) - (.usernames // []))' \
      <<<"$new" >"$CASE_DIR/case.json.tmp"
  fi
  [[ $? == 0 && -s "$CASE_DIR/case.json.tmp" ]] && mv "$CASE_DIR/case.json.tmp" "$CASE_DIR/case.json" \
    || die "couldn't save the details of this case, so nothing was checked. Is the disk full? ($CASE_DIR)"
  local gone handle
  for gone in "${removals[@]+"${removals[@]}"}"; do
    handle="$(clean_username "$gone")"   # a pasted profile link means the username in it, unless the link itself is in the case
    [[ -n "$handle" ]] && ! jq -e --arg w "$gone" '[del(.id,.title,.created,.updated) | .. | strings | select(. == $w)] | length > 0' "$CASE_DIR/case.json" >/dev/null && gone="$handle"
    if jq -e --arg v "${gone#@}" --arg w "$gone" '[del(.id,.title,.created,.updated) | .. | strings | select(. == $v or . == $w)] | length > 0' "$CASE_DIR/case.json" >/dev/null; then
      jq --arg v "${gone#@}" --arg w "$gone" 'def hit: . == $v or . == $w;
        with_entries(if (.value|type) == "array" then .value |= map(select(hit|not))
                     elif (.key|IN("id","title","created","updated")) then . elif (.value|type) == "string" and (.value|hit) then .value = "" else . end)' \
        "$CASE_DIR/case.json" >"$CASE_DIR/case.json.tmp" && mv "$CASE_DIR/case.json.tmp" "$CASE_DIR/case.json"
      for z in sherlock whatsmyname maigret; do
        [[ -n "$handle" ]] || continue
        jq -e --arg h "$handle" '[(.usernames // [])[], (.variants // [])[]] | index($h) != null' "$CASE_DIR/case.json" >/dev/null && continue   # only a link with that name was removed
        rm -f -- "$R/$z/$handle.csv" "$R/$z/$handle.log" "$R/$z/report_${handle}_simple.json"
        [[ -f "$R/$z/.handles" ]] && { grep -vxF -- "$handle" "$R/$z/.handles" >"$R/$z/.h"; mv "$R/$z/.h" "$R/$z/.handles"; }
      done
      ok "removed $gone from the case"
    else
      skipped+=("nothing in this case matches \"$gone\", so nothing was removed")
    fi
  done
  # Read back merged values so reruns without flags still use saved identifiers.
  mapfile -t usernames < <(jq -r '(.usernames // [])[]' "$CASE_DIR/case.json")
  mapfile -t gen < <(jq -r '(.variants // [])[]' "$CASE_DIR/case.json")
  email="$(jq -r '.email // ""' "$CASE_DIR/case.json")"
  phone="$(jq -r '.phone // ""' "$CASE_DIR/case.json")"
  region="$(jq -r '.region // "US"' "$CASE_DIR/case.json")"

  # Files. Missing ones are collected and reported at the end, so they don't scroll out of sight.
  local src p f n=0
  copy_image() { # Browsers on Windows save photos as .jfif, and some files have no ending at all.
    local base="${1##*/}" ext
    ext="$(photo_type "$1")"
    [[ "$ext" == same ]] && base="" || { [[ "$base" =~ \.([Jj][Ff][Ii][Ff]|[Jj][Pp][Ee]|[Pp][Jj][Pp][Ee]?[Gg])$ ]] && base="${base%.*}"; base="$base.$ext"; }
    keep_file "$1" "$CASE_DIR/images" "$base"
  }
  local odd
  for src in "${images[@]+"${images[@]}"}"; do
    p="$(to_linux_path "$src")"
    if [[ -d "$p" ]]; then
      local before=$n
      while IFS= read -r -d '' f; do copy_image "$f" && ((n++)); done \
        < <(find "$p" -maxdepth 1 -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.gif' -o -iname '*.heic' -o -iname '*.bmp' -o -iname '*.jfif' -o -iname '*.avif' \) -print0)
      (( n == before )) && [[ -z "$(find "$p" -maxdepth 1 -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.gif' -o -iname '*.bmp' -o -iname '*.heic' -o -iname '*.jfif' -o -iname '*.avif' \) -print -quit)" ]] \
        && skipped+=("no photos found in folder: $src")
      odd="$(find "$p" -maxdepth 1 -type f ! \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.gif' -o -iname '*.heic' -o -iname '*.bmp' -o -iname '*.jfif' -o -iname '*.avif' -o -name '.*' -o -iname 'desktop.ini' -o -iname 'thumbs.db' \) | wc -l)"
      (( odd > 0 )) && skipped+=("$odd file(s) in $src that aren't photos by their name (use --video for clips)")
    elif [[ -f "$p" && -z "$(photo_type "$p")" ]]; then
      skipped+=("not a photo: $src (use --video for clips and --document for documents)")
    elif [[ -f "$p" ]]; then
      copy_image "$p" && ((n++))
    else
      skipped+=("photo path not found: $src")
    fi
  done
  (( n > 0 )) && { ok "added $n photo(s)"; done_steps+=("$n new photo(s)"); }

  for src in "${documents[@]+"${documents[@]}"}"; do
    p="$(to_linux_path "$src")"
    if [[ -f "$p" ]]; then
      n=0; keep_file "$p" "$CASE_DIR/documents" || n=$?
      (( n == 2 )) || done_steps+=("document $(basename "$p")")
    else skipped+=("document not found: $src"); fi
  done
  if [[ -n "$headers_file" ]]; then
    p="$(to_linux_path "$headers_file")"
    if [[ "$p" -ef "$CASE_DIR/input/headers.eml" ]]; then :
    elif [[ -f "$p" ]]; then
      cmp -s -- "$p" "$CASE_DIR/input/headers.eml" || { [[ -f "$CASE_DIR/input/headers.eml" ]] && set_aside "$CASE_DIR/input/headers.eml"; cp -- "$p" "$CASE_DIR/input/headers.eml"; }
      done_steps+=("email headers"); else skipped+=("email headers file not found: $headers_file"); fi
  fi
  if [[ -n "$chat_file" ]]; then
    p="$(to_linux_path "$chat_file")"
    if [[ -f "$p" ]]; then
      local kind=txt
      case "$p" in *.[jJ][sS][oO][nN]) kind=json ;; *.[zZ][iI][pP]) kind=zip ;; esac
      # Copy first, then drop the old one: the file given can be the copy already in this case.
      if cp -- "$p" "$CASE_DIR/input/.new-chat"; then
        new_chat "$kind"
      else
        rm -f "$CASE_DIR/input/.new-chat"; skipped+=("chat file couldn't be copied, so the earlier one was kept: $chat_file")
      fi
    elif [[ -d "$p" ]]; then   # a folder made by Telegram for the computer, or an unpacked export
      if "$PY" "$SCRIPT_DIR/voices.py" --pack "$p" "$CASE_DIR/input/.new-chat"; then
        new_chat zip
      else
        rm -f "$CASE_DIR/input/.new-chat"; skipped+=("no exported chat in that folder: $chat_file")
      fi
    else
      skipped+=("chat file not found: $chat_file")
    fi
  fi

  # Chat screenshots are kept, and read again together, so more can be added later.
  if (( ${#chat_images[@]} )); then
    local -a shots=(); local n=0 screens="$CASE_DIR/input/screens"
    mkdir -p "$screens"; n="$(find "$screens" -type f | wc -l)"
    for src in "${chat_images[@]}"; do
      p="$(to_linux_path "$src")"
      if [[ -d "$p" ]]; then while IFS= read -r -d '' f; do shots+=("$f"); done < <(find "$p" -maxdepth 1 -type f \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \) -print0 | sort -z)
      elif [[ -f "$p" ]]; then shots+=("$p"); else skipped+=("chat screenshot not found: $src"); fi
    done
    for p in "${shots[@]+"${shots[@]}"}"; do
      find "$screens" -type f -exec cmp -s -- "$p" {} \; -print -quit | grep -q . && continue   # already here
      printf -v f '%s/%04d.%s' "$screens" "$((++n))" "${p##*.}"
      cp -- "$p" "$f" || skipped+=("chat screenshot couldn't be copied: $p")
    done
    if ! have tesseract; then skipped+=("chat screenshots (Tesseract isn't installed; run setup)")
    elif compgen -G "$screens/*" >/dev/null; then
      info "Reading the chat screenshots"
      if "$PY" "$SCRIPT_DIR/screens.py" "$CASE_DIR/input/.new-chat" "$(jq -r '.name // "" | if . == "" then "Them" else . end' "$CASE_DIR/case.json")" "$screens"/*; then
        new_chat txt
        echo "  Check what was read, and correct it if needed: $CASE_DIR/input/chat.txt"
      else
        rm -f "$CASE_DIR/input/.new-chat"; skipped+=("no messages could be read from the chat screenshots")
      fi
    fi
  fi

  # Videos: pull a handful of frames so they can be reverse-searched like photos.
  for src in "${videos[@]+"${videos[@]}"}"; do
    p="$(to_linux_path "$src")"
    if [[ ! -f "$p" ]]; then skipped+=("video not found: $src"); continue; fi
    if ! have ffmpeg; then skipped+=("video (ffmpeg isn't installed; run setup)"); log_run ffmpeg skipped 0 "not installed"; continue; fi
    local stem dur step
    # The tag keeps two different videos called clip.mp4 apart.
    stem="$(basename "${p%.*}" | tr -d '\n' | tr -c 'A-Za-z0-9._-' '_')"
    stem="video-${stem:0:80}-$(sha256sum <"$p" | cut -c1-6)"
    dur="$(timeout 30 ffprobe -protocol_whitelist file -v error -show_entries format=duration -of csv=p=0 "$p" 2>/dev/null | cut -d. -f1)"
    [[ "$dur" =~ ^[0-9]+$ ]] || dur=6   # some recordings don't say how long they are ("N/A")
    step=$(( 10#$dur / 6 )); (( step < 1 )) && step=1
    # Six jumps into the film, not one pass over all of it: an hour of 8K would take many minutes.
    for ((n = 0; n < 6 && n * step + step / 2 < 10#$dur + (10#$dur == 0); n++)); do
      timeout 60 ffmpeg -nostdin -protocol_whitelist file -loglevel error -y -ss "$((n * step + step / 2))" -i "$p" -frames:v 1 -q:v 2 "$CASE_DIR/images/${stem}-frame0$((n + 1)).jpg" 2>>"$R/ffmpeg.log" || break
    done
    if ! compgen -G "$CASE_DIR/images/${stem}-frame*.jpg" >/dev/null; then   # a raw recording has nothing to jump by
      timeout 90 ffmpeg -nostdin -protocol_whitelist file -loglevel error -y -i "$p" -vf "fps=1/$step" -frames:v 6 -q:v 2 "$CASE_DIR/images/${stem}-frame%02d.jpg" 2>>"$R/ffmpeg.log"
    fi
    if compgen -G "$CASE_DIR/images/${stem}-frame*.jpg" >/dev/null; then
      ok "took frames from $(basename "$p")"; log_run ffmpeg ok 0 "$(basename "$p")"; done_steps+=("video frames")
    else
      skipped+=("video could not be read: $(basename "$p")"); log_run ffmpeg error 0 "$(basename "$p")"
    fi
  done

  local have_images=0
  compgen -G "$CASE_DIR/images/*.*" >/dev/null && have_images=1

  # AI detector model (optional; marker and metadata checks always run in dashboard.py)
  if (( ai_model )); then
    if (( ! have_images )); then
      log_run ai-model skipped 0 "no local images"
    elif "$PY" -c "import transformers, torch" 2>/dev/null; then
      : >"$R/ai_model.log"
      run_step "AI-image detector (the first run downloads the model)" "$R/ai_model.log" "$PY" "$SCRIPT_DIR/ai_model.py" "$CASE_DIR"
      log_run ai-model "$([[ $STEP_RC == 0 ]] && echo ok || echo error)" "$STEP_SECS" "exit $STEP_RC"
    else
      skipped+=("AI detector model (install it with: $SELF setup --with-ai)")
      log_run ai-model skipped 0 "not installed (setup --with-ai)"
    fi
  fi

  # Username scans are slow, so only handles without a kept result are scanned (all of them with --refresh).
  if (( ${#usernames[@]} )); then
    scan_handles sherlock "Sherlock" 2 "${usernames[@]}" "${gen[@]+"${gen[@]}"}"
    (( offline )) || scan_handles whatsmyname "WhatsMyName" 1 "${usernames[@]}"
    # Variants only go through Sherlock; Maigret is slow enough on the main handles.
    if (( quick )); then log_run maigret skipped 0 "--quick"; else scan_handles maigret "Maigret (deep scan)" 6 "${usernames[@]}"; fi
  fi

  # socialscan: is each handle / the email taken on the big platforms
  if have socialscan && { (( ${#usernames[@]} )) || [[ -n "$email" ]]; }; then
    local -a ss_q=("${usernames[@]+"${usernames[@]}"}")
    [[ -n "$email" ]] && ss_q+=("$email")
    local ss_want; ss_want="$(printf '%s\n' "${ss_q[@]}" | sort)"
    if (( refresh )) || [[ "$(cat "$R/.socialscan" 2>/dev/null)" != "$ss_want" ]]; then
      : >"$R/socialscan.log"
      local nobody; nobody="$(nonsense_name)"   # searched too, to catch platforms that say yes to anything
      [[ -n "$email" ]] && ss_q+=("$nobody@gmail.com")
      (( ${#usernames[@]} )) && ss_q+=("$nobody")
      rm -f "$R/socialscan.new"
      run_step "Big-platform check (socialscan)" "$R/socialscan.log" socialscan "${ss_q[@]}" --json "$R/socialscan.new"
      log_run socialscan "$([[ $STEP_RC == 0 ]] && echo ok || echo error)" "$STEP_SECS" "exit $STEP_RC"
      if (( STEP_RC == 0 )) && jq -e '[.[][]? | select((.success|tostring|ascii_downcase) == "true")] | length > 0' "$R/socialscan.new" >/dev/null 2>&1; then
        mv -f "$R/socialscan.new" "$R/socialscan.json"; printf '%s' "$ss_want" >"$R/.socialscan"
      elif [[ "$(cat "$R/.socialscan" 2>/dev/null)" == "$ss_want" ]]; then
        rm -f "$R/socialscan.new"; skipped+=("Big-platform check was blocked, so the earlier result was kept")
      else
        [[ -f "$R/socialscan.new" ]] && mv -f "$R/socialscan.new" "$R/socialscan.json"
        rm -f "$R/.socialscan"; skipped+=("Big-platform check was blocked, so it will be tried again next time")
      fi
    fi
  fi

  # Email
  if [[ -n "$email" ]]; then
    if (( email_probe )); then
      if [[ -d "$R/.holehe.old" ]]; then rm -rf "$R/holehe"; mv "$R/.holehe.old" "$R/holehe"; fi   # a refresh that was stopped halfway
      if (( ! refresh )) && [[ "$(cat "$R/holehe/.email" 2>/dev/null)" == "$email" ]]; then
        ok "email service check unchanged, reusing it"
      elif have holehe; then
        rm -rf "$R/.holehe.old"
        [[ "$(cat "$R/holehe/.email" 2>/dev/null)" == "$email" ]] && mv "$R/holehe" "$R/.holehe.old"
        rm -rf "$R/holehe"; mkdir -p "$R/holehe"; : >"$R/holehe.log"
        run_step "Email service check (Holehe)" "$R/holehe.log" run_holehe "$R/holehe" "$email"
        log_run holehe "$([[ $STEP_RC == 0 ]] && echo ok || echo error)" "$STEP_SECS" "exit $STEP_RC"
        if (( STEP_RC == 0 && $(answered "$R" holehe) > 0 )); then
          printf '%s' "$email" >"$R/holehe/.email"; rm -rf "$R/.holehe.old"
          decoy_fresh holehe || run_step "Finding sites that say yes to any address" "$R/holehe.log" decoy_scan holehe
          [[ -f "$TOOLS_HOME/decoy/holehe/decoy.json" ]] && cp "$TOOLS_HOME/decoy/holehe/decoy.json" "$R/holehe/decoy.json"
        elif [[ -d "$R/.holehe.old" ]]; then
          rm -rf "$R/holehe"; mv "$R/.holehe.old" "$R/holehe"; skipped+=("Email service check didn't get through, so the earlier result was kept")
        else
          skipped+=("Email service check failed or was blocked, so it will be tried again next time")
        fi
      else
        skipped+=("email service check (Holehe isn't installed; run setup)"); log_run holehe skipped 0 "not installed"
      fi
    elif [[ ! -d "$R/holehe" ]]; then
      log_run holehe skipped 0 "not requested (--email-probe)"
    fi
  fi

  # Twilio Lookup
  if (( twilio )); then
    if [[ -z "$phone" ]]; then
      skipped+=("Twilio lookup (no phone number in this case)"); log_run twilio skipped 0 "no phone number"
    else
      twilio_lookup "$phone" "$region" "$R"
    fi
  fi

  # QR codes, watermarks and writing in the pictures, so links in them are checked too.
  if { have tesseract || have zbarimg; } && { (( have_images )) || compgen -G "$CASE_DIR/documents/*.*" >/dev/null; }; then
    info "Reading what is written in the pictures"
    "$PY" "$SCRIPT_DIR/photos.py" "$CASE_DIR" --read || skipped+=("reading the pictures failed")
  fi

  # Chat first: links and wallets written in the chat are passed on to the checks below.
  if compgen -G "$CASE_DIR/input/chat.*" >/dev/null; then
    # Voice messages in the export are written down first, on this PC, so what is said counts like what is written.
    if [[ -f "$CASE_DIR/input/chat.zip" ]]; then
      if "$PY" -c "import faster_whisper" 2>/dev/null; then info "Listening to the voice messages (this can take some minutes)"; fi
      "$PY" "$SCRIPT_DIR/voices.py" "$CASE_DIR" 2>"$R/voices.log" || skipped+=("the voice messages couldn't be read; see results/voices.log")
    else
      rm -f "$R/voices.json"
    fi
    info "Reading the chat"
    "$PY" "$SCRIPT_DIR/chat.py" "$CASE_DIR" || skipped+=("chat analysis failed")
    done_steps+=("chat")
    # A second reader, when Ollama and the model are on this PC. The chat doesn't leave it.
    local reader_rc=3
    if (( ! quick )); then
      reader_rc=0; reader_there || reader_rc=$?
      if [[ -f "$TOOLS_HOME/reader-on" ]] && (( reader_rc != 0 )); then   # it was set up once, so somebody counts on it
        if (( reader_rc == 3 )) && [[ -z "${CATFISH_READER_URL:-}" ]] && have ollama && start_ollama; then reader_rc=0; reader_there || reader_rc=$?; fi
        (( reader_rc == 0 )) || skipped+=("the language model didn't read the chat: ${READER_SAYS:-no answer}. Try: $SELF reader")
      fi
    fi
    if (( reader_rc == 0 )); then
      : >"$R/reader.log"
      run_step "The language model on this PC reads the chat" "$R/reader.log" "$PY" "$SCRIPT_DIR/chat.py" "$CASE_DIR" --reader
      (( STEP_RC == 0 )) || skipped+=("the language model's reading of the chat failed; see results/reader.log")
    fi
  fi

  # Extra checks: email, profiles, story, links, wallets, documents, headers
  info "Extra checks (email, profiles, their story, links, money, documents)"
  local -a enrich_args=("$CASE_DIR")
  (( offline )) && enrich_args+=(--offline)
  "$PY" "$SCRIPT_DIR/enrich.py" "${enrich_args[@]}" || skipped+=("extra checks failed")
  if [[ "$(jq -r '.network_down // false' "$R/enrich.json" 2>/dev/null)" == "true" ]]; then
    skipped+=("online lookups: the internet couldn't be reached, so only offline checks ran")
  fi

  # The review runs after the checks so Claude sees their findings.
  if (( llm )) && compgen -G "$CASE_DIR/input/chat.*" >/dev/null; then
    echo "  Sending the conversation to the Anthropic API for review (--llm)."
    : >"$R/review.log"
    run_step "Claude review of the chat" "$R/review.log" "$PY" "$SCRIPT_DIR/chat.py" "$CASE_DIR" --llm
    (( STEP_RC == 0 )) || skipped+=("Claude review failed; see results/review.log")
  elif (( llm )); then
    skipped+=("Claude review (there is no chat in this case; add one with --chat)")
  fi

  # Photo details, once, after any profile pictures found online have been saved.
  if compgen -G "$CASE_DIR/images/*.*" >/dev/null; then
    if have exiftool; then
      exiftool -json -a -u "$CASE_DIR"/images/*.* >"$R/exif.json" 2>"$R/exif.log"
      log_run exiftool ok 0 "$(find "$CASE_DIR/images" -maxdepth 1 -type f | wc -l) file(s)"
    else
      skipped+=("photo details (ExifTool isn't installed; run setup)"); log_run exiftool skipped 0 "not installed"
    fi
  fi

  # The town a photo was taken in, and other pages that use it (only when asked for).
  if (( image_search || faces )) || grep -q GPSPosition "$R/exif.json" 2>/dev/null || [[ -f "$R/photos.json" ]]; then
    if (( image_search )) && [[ -z "${GOOGLE_VISION_KEY:-}" ]]; then
      skipped+=("image search (set GOOGLE_VISION_KEY first; the README says how)"); log_run image-search skipped 0 "no key"; image_search=0
    elif (( image_search )); then
      info "Looking for their photos on the web (this sends them to Google)"
    fi
    local -a photo_args=("$CASE_DIR")
    (( offline )) && photo_args+=(--offline)
    (( image_search )) && photo_args+=(--image-search)
    if (( faces )); then
      if has_faces; then info "Comparing the faces in the photos"; photo_args+=(--faces); else skipped+=("face comparison (install it with: $SELF setup --with-faces)"); fi
    fi
    (( refresh )) && photo_args+=(--refresh)
    "$PY" "$SCRIPT_DIR/photos.py" "${photo_args[@]}" || skipped+=("photo places and image search failed")
  fi

  # Dashboard (also flips images, hashes evidence, cross-checks other cases)
  info "Building the dashboard"
  "$PY" "$SCRIPT_DIR/dashboard.py" "$CASE_DIR" || die "dashboard build failed"

  echo
  if (( ${#skipped[@]} )); then
    printf '%sSkipped or not found:%s\n' "$c_yellow" "$c_off"
    local s; for s in "${skipped[@]}"; do echo "  - $s"; done
    echo
  fi
  if [[ "$(jq -r '.needs_them // empty' "$R/chat.json" 2>/dev/null)" != "" ]]; then
    printf '%sOne question:%s which person in the chat is them?\n' "$c_yellow" "$c_off"
    jq -r '.senders | to_entries[] | "  - \"\(.key | gsub("[[:cntrl:]]"; ""))\" (\(.value) messages)"' "$R/chat.json"
    echo "  Tell me with:  $SELF run $slug --chat-them \"THEIR NAME\""
    echo
  fi
  printf '%sDone.%s Your dashboard:\n    %s\n' "$c_green" "$c_off" "$CASE_DIR/dashboard.html"
  if is_wsl && have wslpath; then echo "    Windows path: $(wslpath -w "$CASE_DIR/dashboard.html")"; fi
  echo "  Add more later with:  $SELF run $slug --phone ... --images ... (earlier results are kept)"
  (( no_open )) || open_file "$CASE_DIR/dashboard.html"
}

twilio_lookup() {
  local phone="$1" region="$2" R="$3" e164 code start
  e164="$("$(report_python)" -c '
import sys
try:
    import phonenumbers
    sys.path.insert(0, sys.argv[3])
    from common import phone_text
    n = phonenumbers.parse(phone_text(sys.argv[1], sys.argv[2]), sys.argv[2])
    print(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164))
except Exception:
    pass' "$phone" "$region" "$SCRIPT_DIR")"
  if [[ -z "$e164" ]]; then
    local digits="${phone//[^0-9+]/}"
    [[ "$digits" == +* ]] && e164="$digits"
  fi
  [[ -n "$e164" ]] || { warn "could not format $phone for Twilio"; log_run twilio error 0 "unparseable number"; return; }
  if [[ -f "$R/twilio.json" && "$(jq -r '.phone_number // ""' "$R/twilio.json" 2>/dev/null)" == "$e164" ]]; then
    ok "Twilio lookup for $e164 already done, reusing it (no new charge)"
    return
  fi

  info "Twilio Lookup: $e164"
  start=$(date +%s)
  # Credentials go through curl's stdin config so they never show up in the process list.
  local token="${TW_TOKEN//\\/\\\\}"; token="${token//\"/\\\"}"
  code="$(printf 'user = "%s:%s"\n' "$TW_SID" "$token" | curl -sS -K - -G \
    "https://lookups.twilio.com/v2/PhoneNumbers/${e164/+/%2B}" \
    --data-urlencode "Fields=line_type_intelligence,caller_name" \
    -o "$R/twilio.new" -w '%{http_code}' 2>"$R/twilio.log")"
  if [[ "$code" == "200" ]]; then
    mv -f "$R/twilio.new" "$R/twilio.json"
    ok "Twilio: $(jq -r '[.line_type_intelligence.type, .caller_name.caller_name] | map(select(. != null)) | join(", ")' "$R/twilio.json" 2>/dev/null)"
    log_run twilio ok "$(( $(date +%s) - start ))" "HTTP 200"
  else
    local msg; msg="$(jq -r '.message // empty' "$R/twilio.new" 2>/dev/null)"
    [[ "$code" == 000 ]] && code=none
    if [[ "${code:-none}" == none ]]; then warn "Twilio couldn't be reached. Try again later"; else warn "Twilio said no (HTTP $code) ${msg}"; fi
    log_run twilio error "$(( $(date +%s) - start ))" "HTTP ${code:-none} ${msg}"
    rm -f "$R/twilio-error.json"; [[ -s "$R/twilio.new" ]] && mv -f "$R/twilio.new" "$R/twilio-error.json"; rm -f "$R/twilio.new"   # an earlier good result stays
  fi
}

cmd_report() {
  case "${1:-}" in
    ""|-h|--help) echo "$SELF report NAME    rebuild one case's dashboard"; echo "$SELF report --all   rebuild every case"; return ;;
    --all) local d; for d in "$CASES_HOME"/*/; do read_again "$d"; done
      "$(report_python)" "$SCRIPT_DIR/dashboard.py" --all "$CASES_HOME" || die "rebuild failed"; return ;;
  esac
  local slug; slug="$(slugify "$1")" || exit 1
  CASE_DIR="$CASES_HOME/$slug"
  [[ -f "$CASE_DIR/case.json" ]] || die "there is no case called \"$1\". See your cases with: $SELF list"
  read_again "$CASE_DIR"
  "$(report_python)" "$SCRIPT_DIR/dashboard.py" "$CASE_DIR" && ok "$CASE_DIR/dashboard.html"
}

# A chat that an older version read has no picture of how it went. Reading it again takes seconds and looks nothing up.
read_again() {
  [[ -f "$1/results/chat.json" ]] && have jq && jq -e 'type == "object" and (has("pace") or has("error") or has("needs_them") | not)' "$1/results/chat.json" >/dev/null 2>&1 || return 0
  "$(report_python)" "$SCRIPT_DIR/chat.py" "$1" >/dev/null || warn "the chat of $(basename "$1") could not be read again"
}

cmd_compare() {
  case "${1:-}" in -h|--help) echo "$SELF compare [--no-open]   cross-check every case and open the overview"; return ;; esac
  [[ -d "$CASES_HOME" ]] && compgen -G "$CASES_HOME/*/case.json" >/dev/null || die "no cases yet. Start one with: $SELF"
  info "Rebuilding every case and cross-checking"
  "$(report_python)" "$SCRIPT_DIR/dashboard.py" --all "$CASES_HOME" || die "compare failed"
  ok "$CASES_HOME/overview.html"
  [[ "${1:-}" == "--no-open" ]] || open_file "$CASES_HOME/overview.html"
}

cmd_open() {
  case "${1:-}" in ""|-h|--help) echo "$SELF open NAME   open a case's dashboard. See names with: $SELF list"; return ;; esac
  local slug; slug="$(slugify "$1")" || exit 1
  local f="$CASES_HOME/$slug/dashboard.html"
  [[ -f "$f" || ! -f "$CASES_HOME/$slug/case.json" ]] || die "this case has no page yet, because its check was stopped. Make one with: $SELF report \"$1\""
  [[ -f "$f" ]] || die "there is no case called \"$1\". See your cases with: $SELF list"
  open_file "$f"
}

cmd_delete() {
  case "${1:-}" in ""|-h|--help) echo "$SELF delete NAME [--yes]   permanently delete a case and everything in it"; return ;; esac
  local slug dir answer
  slug="$(slugify "$1")" || exit 1
  dir="$CASES_HOME/$slug"
  [[ -f "$dir/case.json" && ! -L "$dir" ]] || die "there is no case called \"$1\". See your cases with: $SELF list"
  if have flock && [[ -f "$dir/.lock" ]]; then
    exec 9<"$dir/.lock"
    flock -n 9 || die "this case is being checked right now. Wait for that to finish, then delete it"
  fi
  echo "This permanently deletes the case \"$slug\":"
  echo "    $dir"
  echo "    $(find "$dir" -type f | wc -l) files, $(du -sh "$dir" | cut -f1): photos, chat, documents, results and evidence. There is no undo."
  if [[ "${2:-}" != "--yes" ]]; then
    [[ -t 0 ]] || die "nothing was deleted. To delete without the question, add --yes"
    read -r -p "  Type the case name to confirm: " answer
    [[ "$answer" == "$slug" || "$answer" == "$1" ]] || { echo "Nothing was deleted."; return 1; }
  fi
  rm -rf -- "$dir" || die "could not delete $dir"
  rm -rf -- "$TOOLS_HOME/cache/http"   # saved lookup answers, which can include their domains and wallets
  # The other cases may still point at this one, so rebuild them.
  "$(report_python)" "$SCRIPT_DIR/dashboard.py" --all "$CASES_HOME" >/dev/null || warn "the other dashboards could not be refreshed; run: $SELF compare"
  ok "deleted $slug"
  echo "  Ticks and notes you made on its page are kept by your browser, not in the case. If you didn't use"
  echo "  \"Erase my ticks and notes\" on the page first, clear your browser's site data to remove them."
  echo "  On an SSD, deleted files can sometimes be recovered. Full-disk encryption is the real protection."
}

# Which checks worked, without anything about the person, to paste when asking for help.
cmd_problem() {
  case "${1:-}" in ""|-h|--help) echo "$SELF problem NAME   show which checks worked, safe to paste when asking for help. See names with: $SELF list"; return ;; esac
  local dir; dir="$(slugify "$1")" || exit 1
  dir="$CASES_HOME/$dir"
  [[ -f "$dir/case.json" ]] || die "there is no case called \"$1\". See your cases with: $SELF list"
  "$(report_python)" "$SCRIPT_DIR/problem_report.py" "$dir"
}

# Sites change their pages without telling anyone. This finds out before a case does.
cmd_check_sources() {
  case "${1:-}" in -h|--help) echo "$SELF check-sources   ask every source something with a known answer (about a minute). Nothing from your cases is used"; return ;; esac
  "$(report_python)" "$SCRIPT_DIR/selfcheck.py"
}

# Open a web address, in the Windows browser under WSL.
open_url() {
  if is_wsl; then
    if have wslview && wslview "$1" >/dev/null 2>&1; then return; fi
    if have explorer.exe; then explorer.exe "$1" >/dev/null 2>&1; return 0; fi
  fi
  if have xdg-open; then xdg-open "$1" >/dev/null 2>&1 & fi
  return 0
}

# The same checks from a page in the browser. Only this computer can reach it.
cmd_app() {
  local no_open=0
  case "${1:-}" in
    -h|--help) echo "$SELF app [--no-open]   start checks from a page in your browser instead of typing. Stop it with Ctrl-C."; return ;;
    --no-open) no_open=1 ;;
    "") ;;
    *) die "unknown option for app: $1 (try: $SELF app --help)" ;;
  esac
  [[ -x "$VENV/bin/python" ]] || have sherlock || have maigret || die "the tools aren't installed yet. Run this first: $SELF setup"
  mkdir -p "$CASES_HOME"; chmod 700 "$CASES_HOME"
  local url
  exec 8< <(exec "$(report_python)" "$SCRIPT_DIR/app.py" "$CASES_HOME" "$SCRIPT_DIR/$(basename "$0")")
  local server=$!
  IFS= read -r url <&8 || die "the page could not be started"
  info "Catfish Check is open at:"
  echo "    $url"
  echo "  Keep this window open while you use it. Press Ctrl-C to close it."
  (( no_open )) || open_url "$url"
  trap 'kill "$server" 2>/dev/null; echo; echo "Closed."; exit 0' INT TERM HUP   # HUP: the window was closed
  while kill -0 "$server" 2>/dev/null; do sleep 0.5; done
}

# A finished example, built from made-up data in its own folder. Needs no setup and no internet.
cmd_demo() {
  case "${1:-}" in
    -h|--help) echo "$SELF demo [--no-open]   build and open a made-up example, to see what you get. Nothing is looked up online."; return ;;
    ""|--no-open) ;;
    *) die "unknown option for demo: $1 (try: $SELF demo --help)" ;;
  esac
  local dir="$TOOLS_HOME/demo"
  have python3 || die "python3 is missing. Run: $SELF setup"
  mkdir -p "$TOOLS_HOME"
  info "Building the example (all of it is made up)"
  "$(report_python)" "$SCRIPT_DIR/demo.py" "$dir" || die "could not build the example"
  ok "$dir/example-mark/dashboard.html"
  echo "  It is separate from your own cases. To remove it, delete the folder $dir"
  [[ "${1:-}" == "--no-open" ]] || open_file "$dir/example-mark/dashboard.html"
}

cmd_list() {
  if ! compgen -G "$CASES_HOME/*/case.json" >/dev/null; then
    echo "No cases yet. Start one with: $SELF"
    echo "To see a finished example first: $SELF demo"
    return
  fi
  local d
  {
    printf 'NAME\tUPDATED\tUSERNAMES\tTHEY SAY THEY ARE\n'
    for d in "$CASES_HOME"/*/; do
      [[ -f "$d/case.json" ]] || continue
      jq -r '"\(.id)\t\((.updated // .created // "")[0:10])\t\((.usernames // []) | join(","))\t\(.name // "")"' "$d/case.json" 2>/dev/null || printf '%s\t(its case.json is damaged)\n' "$(basename "$d")"
    done
  } | if have column; then column -t -s $'\t'; else cat; fi
}

case "${1:-}" in
  "") cmd_wizard ;;
  new|start) shift; cmd_wizard ;;
  setup) shift; cmd_setup "$@" ;;
  reader) shift; cmd_reader "$@" ;;
  update) shift; cmd_update "$@" ;;
  twilio-setup) shift; cmd_twilio_setup ;;
  doctor) shift; cmd_doctor ;;
  run) shift; cmd_run "$@" ;;
  report) shift; cmd_report "$@" ;;
  compare) shift; cmd_compare "$@" ;;
  open) shift; cmd_open "$@" ;;
  delete) shift; cmd_delete "$@" ;;
  list) shift; cmd_list ;;
  demo) shift; cmd_demo "$@" ;;
  app) shift; cmd_app "$@" ;;
  problem) shift; cmd_problem "$@" ;;
  check-sources) shift; cmd_check_sources "$@" ;;
  -h|--help|help) usage ;;
  *) die "unknown command: $1. Run $SELF --help to see the commands" ;;
esac
