#!/usr/bin/env bash
# catfish-check: free, consent-based dating-profile verification toolkit for WSL / Linux.
#
#   ./catfish-check.sh setup [--with-ai]
#   ./catfish-check.sh twilio-setup      save Twilio Lookup credentials (optional, ~1 cent per check)
#   ./catfish-check.sh run --case NAME [--username U ...] [--email E] [--phone P] [options]
#   ./catfish-check.sh report NAME|--all rebuild dashboards from saved results
#   ./catfish-check.sh compare           cross-check every case and open the overview page
#   ./catfish-check.sh open NAME         open a case dashboard in your Windows browser
#   ./catfish-check.sh list              list cases
#
# Only checks public information. It never logs in, never scrapes behind a login,
# and never sends anything to the person being checked.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CASES_HOME="${CATFISH_HOME:-$HOME/catfish-cases}"
TOOLS_HOME="${CATFISH_TOOLS:-$HOME/.local/share/catfish-check}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}/catfish-check"
VENV="$TOOLS_HOME/venv"
export PATH="$HOME/.local/bin:$PATH"

c_bold=$'\e[1m'; c_red=$'\e[31m'; c_green=$'\e[32m'; c_yellow=$'\e[33m'; c_off=$'\e[0m'
[[ -t 1 ]] || { c_bold=; c_red=; c_green=; c_yellow=; c_off=; }

info()  { printf '%s==>%s %s\n' "$c_bold" "$c_off" "$*"; }
ok()    { printf '  %s✓%s %s\n' "$c_green" "$c_off" "$*"; }
warn()  { printf '  %s!%s %s\n' "$c_yellow" "$c_off" "$*" >&2; }
die()   { printf '%serror:%s %s\n' "$c_red" "$c_off" "$*" >&2; exit 1; }
have()  { command -v "$1" >/dev/null 2>&1; }

is_wsl() { grep -qi microsoft /proc/version 2>/dev/null; }

usage() {
  sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
  cat <<'EOF'

run options:
  --case NAME          case name (required); results go to ~/catfish-cases/NAME
  --username U         handle to check (repeatable: --username a --username b)
  --variants           also check spelling variants of each handle (. _ - swaps, digits dropped)
  --email E            email address to research
  --phone P            phone number, ideally with country code (+14155550123)
  --region CC          default country for numbers without +code (default: US)
  --name "N"           name the person claims
  --location "L"       location they claim
  --platform P         where you met (Hinge, Tinder, Instagram...)
  --profile-url URL    public profile link
  --images PATH        image file or folder (repeatable; Windows paths like C:\... work)
  --image-url URL      public image URL for one-click reverse search (repeatable)
  --occupation "JOB"   job they claim (doctor, pilot, army, oil rig engineer, broker...)
  --employer "CO"      company or organisation they say they work for
  --their-timezone TZ  where they say they are, as an IANA zone (America/Chicago)
  --link URL           a link they sent you (repeatable). It is never opened
  --wallet ADDR        crypto address they gave you (repeatable)
  --iban IBAN          bank account they gave you (repeatable)
  --document FILE      PDF or image of a document they sent (repeatable)
  --mrz "L1|L2"        the two machine-readable lines at the bottom of a passport photo
  --video FILE         video they sent; frames are extracted and treated as photos (repeatable)
  --email-headers FILE raw headers or .eml of an email they sent you
  --chat FILE          exported chat (WhatsApp .txt, Telegram result.json)
  --chat-them NAME     their name as it appears in the chat export
  --llm                have Claude review the chat (sends it to the Anthropic API; needs a key)
  --offline            skip every online lookup in the extra checks
  --email-probe        also run Holehe (which sites an email is registered on,
                       signup endpoints only; password-reset modules disabled)
  --twilio             Twilio Lookup: caller name + real VoIP detection (~$0.01-0.02)
  --ai-model           run a local AI-image detector model (needs setup --with-ai)
  --quick              skip Maigret (much faster, fewer sites)
  --no-open            don't open the dashboard when finished

Environment: CATFISH_HOME (cases dir), CATFISH_TOOLS (tool install dir),
             CATFISH_AI_MODEL (Hugging Face model id for --ai-model),
             TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN (override twilio-setup)
Optional keys: IPQS_KEY (phone/email fraud score), VT_API_KEY (VirusTotal),
             CHAINABUSE_KEY (crypto scam reports), ANTHROPIC_API_KEY (--llm)
EOF
}

# ---------------------------------------------------------------- setup

cmd_setup() {
  local with_ai=0
  [[ "${1:-}" == "--with-ai" ]] && with_ai=1

  info "Installing system packages (needs sudo)"
  sudo apt-get update -qq || die "apt-get update failed"
  sudo apt-get install -y -qq python3 python3-venv python3-pip pipx \
    libimage-exiftool-perl jq ca-certificates curl ffmpeg || die "apt-get install failed"
  if is_wsl && ! have wslview; then
    sudo apt-get install -y -qq wslu >/dev/null 2>&1 || warn "wslu not installed; will fall back to explorer.exe"
  fi
  ok "system packages"

  pipx ensurepath >/dev/null 2>&1 || true
  local pkg
  for pkg in sherlock-project maigret holehe socialscan; do
    info "pipx install $pkg"
    if pipx list 2>/dev/null | grep -q "package $pkg "; then
      pipx upgrade "$pkg" >/dev/null 2>&1 || true
      ok "$pkg already installed"
    elif pipx install "$pkg" >/dev/null 2>&1; then
      ok "$pkg"
    else
      warn "$pkg failed to install; that check will be skipped (try: pipx install $pkg)"
    fi
  done

  info "Creating helper venv at $VENV"
  mkdir -p "$TOOLS_HOME"
  python3 -m venv "$VENV" || die "could not create venv"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q pillow phonenumbers || die "pip install pillow phonenumbers failed"
  ok "pillow + phonenumbers"
  "$VENV/bin/pip" install -q anthropic && ok "anthropic (for --llm)" || warn "anthropic package not installed; --llm will be unavailable"

  if (( with_ai )); then
    info "Installing CPU PyTorch + transformers for --ai-model (about 1 GB)"
    "$VENV/bin/pip" install -q torch --index-url https://download.pytorch.org/whl/cpu \
      && "$VENV/bin/pip" install -q transformers \
      && ok "AI detector dependencies" \
      || warn "AI detector install failed; --ai-model will be skipped"
  fi

  echo
  cmd_doctor
  echo
  info "Done. Open a new terminal (so PATH picks up ~/.local/bin), then try:"
  echo "    $0 run --case demo --username someuser --images ~/Downloads/profile-pics"
}

cmd_doctor() {
  info "Tool check"
  local t
  for t in sherlock maigret holehe socialscan exiftool ffmpeg jq curl python3; do
    if have "$t"; then ok "$t"; else warn "$t missing"; fi
  done
  if [[ -x "$VENV/bin/python" ]]; then ok "helper venv"; else warn "helper venv missing (run setup)"; fi
  if [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c "import transformers, torch" 2>/dev/null; then
    ok "AI detector model support"
  else
    warn "AI detector model not installed (optional: setup --with-ai)"
  fi
  if load_twilio 2>/dev/null; then ok "Twilio credentials"; else warn "Twilio not configured (optional: twilio-setup)"; fi
  local k
  for k in ANTHROPIC_API_KEY IPQS_KEY VT_API_KEY CHAINABUSE_KEY; do
    [[ -n "${!k:-}" ]] && ok "$k set"
  done
  if is_wsl; then ok "WSL detected"; fi
}

cmd_twilio_setup() {
  info "Twilio Lookup setup"
  echo "  Create a free account at twilio.com, then copy the Account SID and Auth Token"
  echo "  from the console home page. Lookups cost about \$0.008 (line type) + \$0.01 (caller name)."
  local sid token
  read -r -p "  Account SID: " sid
  read -r -s -p "  Auth Token (hidden): " token; echo
  [[ "$sid" =~ ^AC[0-9a-fA-F]{32}$ ]] || die "that doesn't look like an Account SID (AC + 32 hex characters)"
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
  s="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9._-]+/-/g; s/^-+|-+$//g')"
  [[ -n "$s" ]] || die "invalid case name: $1"
  printf '%s' "$s"
}

# Accept Windows paths (C:\Users\me\Pictures) as well as Linux ones.
to_linux_path() {
  local p="$1"
  if [[ "$p" =~ ^[A-Za-z]:[\\/] ]] && have wslpath; then
    wslpath -u "$p"
  else
    printf '%s' "$p"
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
  } | awk -v u="$u" 'length($0) > 2 && $0 != u' | sort -u | head -n 6
}

LOG_FILE=""
log_run() { # tool status seconds detail
  jq -cn --arg tool "$1" --arg status "$2" --argjson seconds "$3" --arg detail "$4" \
    --arg at "$(date -Is)" '{tool:$tool,status:$status,seconds:$seconds,detail:$detail,at:$at}' >>"$LOG_FILE"
}

# run_step TOOL LOGFILE cmd...  (stdout+stderr to LOGFILE, records outcome)
run_step() {
  local tool="$1" out="$2"; shift 2
  local start end rc
  start=$(date +%s)
  "$@" >"$out" 2>&1
  rc=$?
  end=$(date +%s)
  if (( rc == 0 )); then
    ok "$tool finished in $((end - start))s"
    log_run "$tool" ok "$((end - start))" "exit 0"
  else
    warn "$tool exited with $rc (see ${out#"$CASE_DIR"/})"
    log_run "$tool" error "$((end - start))" "exit $rc, see ${out#"$CASE_DIR"/}"
  fi
  return 0
}

report_python() {
  if [[ -x "$VENV/bin/python" ]]; then echo "$VENV/bin/python"; else echo python3; fi
}

open_file() {
  local f="$1"
  if is_wsl; then
    if have wslview; then wslview "$f" >/dev/null 2>&1 && return; fi
    if have explorer.exe; then explorer.exe "$(wslpath -w "$f")" >/dev/null 2>&1; return 0; fi
  fi
  if have xdg-open; then xdg-open "$f" >/dev/null 2>&1 & return; fi
  echo "Open this file in your browser: $f"
}

# ---------------------------------------------------------------- run

cmd_run() {
  local case_name="" email="" phone="" region="US" name="" location="" platform=""
  local profile_url="" email_probe=0 quick=0 no_open=0 variants=0 twilio=0 ai_model=0 u=""
  local occupation="" employer="" their_tz="" mrz="" headers_file="" chat_file="" chat_them="" llm=0 offline=0
  local -a images=() image_urls=() usernames=() links=() wallets=() ibans=() documents=() videos=()

  while (($#)); do
    case "$1" in
      --case) case_name="${2:-}"; shift 2 ;;
      --username) u="${2:-}"; usernames+=("${u#@}"); shift 2 ;;
      --variants) variants=1; shift ;;
      --email) email="${2:-}"; shift 2 ;;
      --phone) phone="${2:-}"; shift 2 ;;
      --region) region="${2:-US}"; shift 2 ;;
      --name) name="${2:-}"; shift 2 ;;
      --location) location="${2:-}"; shift 2 ;;
      --platform) platform="${2:-}"; shift 2 ;;
      --profile-url) profile_url="${2:-}"; shift 2 ;;
      --images) images+=("${2:-}"); shift 2 ;;
      --image-url) image_urls+=("${2:-}"); shift 2 ;;
      --occupation) occupation="${2:-}"; shift 2 ;;
      --employer) employer="${2:-}"; shift 2 ;;
      --their-timezone) their_tz="${2:-}"; shift 2 ;;
      --link) links+=("${2:-}"); shift 2 ;;
      --wallet) wallets+=("${2:-}"); shift 2 ;;
      --iban) ibans+=("${2:-}"); shift 2 ;;
      --document) documents+=("${2:-}"); shift 2 ;;
      --video) videos+=("${2:-}"); shift 2 ;;
      --mrz) mrz="${2:-}"; shift 2 ;;
      --email-headers) headers_file="${2:-}"; shift 2 ;;
      --chat) chat_file="${2:-}"; shift 2 ;;
      --chat-them) chat_them="${2:-}"; shift 2 ;;
      --llm) llm=1; shift ;;
      --offline) offline=1; shift ;;
      --email-probe) email_probe=1; shift ;;
      --twilio) twilio=1; shift ;;
      --ai-model) ai_model=1; shift ;;
      --quick) quick=1; shift ;;
      --no-open) no_open=1; shift ;;
      -h|--help) usage; exit 0 ;;
      *) die "unknown option: $1 (see --help)" ;;
    esac
  done
  [[ -n "$case_name" ]] || die "--case is required"

  local slug; slug="$(slugify "$case_name")"
  CASE_DIR="$CASES_HOME/$slug"
  mkdir -p "$CASE_DIR"/{images,results,evidence,documents,input}
  chmod 700 "$CASES_HOME" "$CASE_DIR" 2>/dev/null || true
  LOG_FILE="$CASE_DIR/results/runlog.jsonl"
  local R="$CASE_DIR/results"
  local PY; PY="$(report_python)"

  info "Case: $slug  ($CASE_DIR)"

  # Variants are generated now so they're saved with the case.
  local -a gen=()
  if (( variants )); then
    local v
    for u in "${usernames[@]+"${usernames[@]}"}"; do
      while IFS= read -r v; do [[ -n "$v" ]] && gen+=("$v"); done < <(username_variants "$u")
    done
  fi

  # Merge inputs into case.json (only overwrite fields given on this run).
  local arr_urls arr_users arr_vars arr_links arr_wallets arr_ibans new
  arr_links="$(printf '%s\n' "${links[@]+"${links[@]}"}" | jq -R . | jq -sc 'map(select(length>0))')"
  arr_wallets="$(printf '%s\n' "${wallets[@]+"${wallets[@]}"}" | jq -R . | jq -sc 'map(select(length>0))')"
  arr_ibans="$(printf '%s\n' "${ibans[@]+"${ibans[@]}"}" | jq -R . | jq -sc 'map(select(length>0))')"
  arr_urls="$(printf '%s\n' "${image_urls[@]+"${image_urls[@]}"}" | jq -R . | jq -sc 'map(select(length>0))')"
  arr_users="$(printf '%s\n' "${usernames[@]+"${usernames[@]}"}" | jq -R . | jq -sc 'map(select(length>0))')"
  arr_vars="$(printf '%s\n' "${gen[@]+"${gen[@]}"}" | jq -R . | jq -sc 'map(select(length>0))')"
  new="$(jq -n --arg id "$slug" --arg title "$case_name" --arg email "$email" \
    --arg phone "$phone" --arg region "$region" --arg name "$name" --arg location "$location" \
    --arg platform "$platform" --arg profile_url "$profile_url" --argjson image_urls "$arr_urls" \
    --argjson usernames "$arr_users" --argjson variants "$arr_vars" --arg now "$(date -Is)" \
    --arg occupation "$occupation" --arg employer "$employer" --arg their_timezone "$their_tz" --arg mrz "$mrz" \
    --arg chat_them "$chat_them" --argjson links "$arr_links" --argjson wallets "$arr_wallets" --argjson ibans "$arr_ibans" \
    '{id:$id,title:$title,email:$email,phone:$phone,region:$region,name:$name,location:$location,
      platform:$platform,profile_url:$profile_url,image_urls:$image_urls,usernames:$usernames,
      variants:$variants,occupation:$occupation,employer:$employer,their_timezone:$their_timezone,
      mrz:$mrz,chat_them:$chat_them,links:$links,wallets:$wallets,ibans:$ibans,updated:$now}
     | with_entries(select(.value != "" and .value != []))')"
  if [[ -f "$CASE_DIR/case.json" ]]; then
    jq --argjson n "$new" '
      . as $o
      | (($o.usernames // []) + (if ($o.username // "") != "" then [$o.username] else [] end)) as $old_users
      | ($o * $n)
      | del(.username)
      | .image_urls = ((($o.image_urls // []) + ($n.image_urls // [])) | unique)
      | .links = ((($o.links // []) + ($n.links // [])) | unique)
      | .wallets = ((($o.wallets // []) + ($n.wallets // [])) | unique)
      | .ibans = ((($o.ibans // []) + ($n.ibans // [])) | unique)
      | .usernames = (($old_users + ($n.usernames // [])) | unique)
      | .variants = (((($o.variants // []) + ($n.variants // [])) | unique) - .usernames)' \
      "$CASE_DIR/case.json" >"$CASE_DIR/case.json.tmp" && mv "$CASE_DIR/case.json.tmp" "$CASE_DIR/case.json"
  else
    jq --arg now "$(date -Is)" '. + {created:$now} | .variants = ((.variants // []) - (.usernames // []))' \
      <<<"$new" >"$CASE_DIR/case.json"
  fi
  # Read back merged values so reruns without flags still use saved identifiers.
  mapfile -t usernames < <(jq -r '(.usernames // [])[]' "$CASE_DIR/case.json")
  mapfile -t gen < <(jq -r '(.variants // [])[]' "$CASE_DIR/case.json")
  email="$(jq -r '.email // ""' "$CASE_DIR/case.json")"
  phone="$(jq -r '.phone // ""' "$CASE_DIR/case.json")"
  region="$(jq -r '.region // "US"' "$CASE_DIR/case.json")"

  # Images
  local src p f n=0
  copy_image() { [[ -e "$CASE_DIR/images/$(basename "$1")" ]] || cp "$1" "$CASE_DIR/images/"; }
  for src in "${images[@]+"${images[@]}"}"; do
    p="$(to_linux_path "$src")"
    if [[ -d "$p" ]]; then
      while IFS= read -r -d '' f; do copy_image "$f" && ((n++)); done \
        < <(find "$p" -maxdepth 1 -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.gif' -o -iname '*.heic' -o -iname '*.bmp' \) -print0)
    elif [[ -f "$p" ]]; then
      copy_image "$p" && ((n++))
    else
      warn "image path not found: $src"
    fi
  done
  (( n > 0 )) && ok "copied $n image(s)"

  # Documents, email headers and chat export are copied into the case so reruns don't need the originals.
  for src in "${documents[@]+"${documents[@]}"}"; do
    p="$(to_linux_path "$src")"
    if [[ -f "$p" ]]; then cp "$p" "$CASE_DIR/documents/" && ok "document: $(basename "$p")"; else warn "document not found: $src"; fi
  done
  if [[ -n "$headers_file" ]]; then
    p="$(to_linux_path "$headers_file")"
    if [[ -f "$p" ]]; then cp "$p" "$CASE_DIR/input/headers.eml"; else warn "email headers file not found: $headers_file"; fi
  fi
  if [[ -n "$chat_file" ]]; then
    p="$(to_linux_path "$chat_file")"
    if [[ -f "$p" ]]; then
      rm -f "$CASE_DIR"/input/chat.*
      case "$p" in *.json) cp "$p" "$CASE_DIR/input/chat.json" ;; *) cp "$p" "$CASE_DIR/input/chat.txt" ;; esac
    else
      warn "chat file not found: $chat_file"
    fi
  fi

  # Videos: pull a handful of frames so they can be reverse-searched like photos.
  for src in "${videos[@]+"${videos[@]}"}"; do
    p="$(to_linux_path "$src")"
    if [[ ! -f "$p" ]]; then warn "video not found: $src"; continue; fi
    if ! have ffmpeg; then warn "ffmpeg missing; skipping $src"; log_run ffmpeg skipped 0 "not installed"; continue; fi
    local stem dur step
    stem="video-$(basename "${p%.*}" | tr -c 'A-Za-z0-9._-' '_')"
    dur="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$p" 2>/dev/null | cut -d. -f1)"
    step=$(( ${dur:-6} / 6 )); (( step < 1 )) && step=1
    if ffmpeg -loglevel error -y -i "$p" -vf "fps=1/$step" -frames:v 6 -q:v 2 "$CASE_DIR/images/${stem}-frame%02d.jpg" 2>>"$R/ffmpeg.log"; then
      ok "extracted frames from $(basename "$p")"; log_run ffmpeg ok 0 "$(basename "$p")"
    else
      warn "could not read $(basename "$p") (see results/ffmpeg.log)"; log_run ffmpeg error 0 "$(basename "$p")"
    fi
  done

  local have_images=0
  compgen -G "$CASE_DIR/images/*.*" >/dev/null && have_images=1

  # EXIF
  if (( have_images )); then
    if have exiftool; then
      info "ExifTool"
      exiftool -json -a -u "$CASE_DIR"/images/*.* >"$R/exif.json" 2>"$R/exif.log"
      ok "metadata extracted"
      log_run exiftool ok 0 "$(find "$CASE_DIR/images" -maxdepth 1 -type f | wc -l) file(s)"
    else
      warn "exiftool missing; skipping metadata"
      log_run exiftool skipped 0 "not installed"
    fi
  fi

  # AI detector model (optional; marker and metadata checks always run in dashboard.py)
  if (( ai_model )); then
    if (( ! have_images )); then
      log_run ai-model skipped 0 "no local images"
    elif "$PY" -c "import transformers, torch" 2>/dev/null; then
      info "AI-image detector model (first run downloads the model)"
      run_step ai-model "$R/ai_model.log" "$PY" "$SCRIPT_DIR/ai_model.py" "$CASE_DIR"
    else
      warn "AI model support not installed (run: $0 setup --with-ai)"
      log_run ai-model skipped 0 "not installed (setup --with-ai)"
    fi
  fi

  # Usernames
  if (( ${#usernames[@]} )); then
    local -a all_handles=("${usernames[@]}" "${gen[@]+"${gen[@]}"}")
    if have sherlock; then
      info "Sherlock: ${all_handles[*]} (a few minutes per handle)"
      rm -rf "$R/sherlock"
      run_step sherlock "$R/sherlock.log" sherlock "${all_handles[@]}" --csv --folderoutput "$R/sherlock" --no-color --timeout 15
    else
      warn "sherlock missing; skipping"; log_run sherlock skipped 0 "not installed"
    fi
    if (( quick )); then
      log_run maigret skipped 0 "--quick"
    elif have maigret; then
      # Variants only go through Sherlock; Maigret is slow enough on the main handles.
      info "Maigret: ${usernames[*]} (can take 5+ minutes per handle)"
      rm -rf "$R/maigret"
      run_step maigret "$R/maigret.log" maigret "${usernames[@]}" -J simple --folderoutput "$R/maigret" \
        --no-progressbar --no-recursion --timeout 15
    else
      warn "maigret missing; skipping"; log_run maigret skipped 0 "not installed"
    fi
  fi

  # socialscan: is each handle / the email taken on the big platforms
  if have socialscan && { (( ${#usernames[@]} )) || [[ -n "$email" ]]; }; then
    local -a ss_q=("${usernames[@]+"${usernames[@]}"}")
    [[ -n "$email" ]] && ss_q+=("$email")
    info "socialscan"
    run_step socialscan "$R/socialscan.log" socialscan "${ss_q[@]}" --json "$R/socialscan.json"
  fi

  # Email
  if [[ -n "$email" ]]; then
    if (( email_probe )); then
      if have holehe; then
        info "Holehe: $email"
        rm -rf "$R/holehe"; mkdir -p "$R/holehe"
        (cd "$R/holehe" && run_step holehe "$R/holehe.log" holehe "$email" --only-used --no-color --no-clear -NP -C)
      else
        warn "holehe missing; skipping"; log_run holehe skipped 0 "not installed"
      fi
    else
      log_run holehe skipped 0 "not requested (--email-probe)"
    fi
  fi

  # Twilio Lookup
  if (( twilio )); then
    if [[ -z "$phone" ]]; then
      log_run twilio skipped 0 "no phone number"
    elif ! load_twilio; then
      warn "Twilio not configured (run: $0 twilio-setup)"; log_run twilio skipped 0 "no credentials"
    else
      twilio_lookup "$phone" "$region" "$R"
    fi
  fi

  # Extra checks: email, profiles, story, links, wallets, documents, headers
  info "Extra checks (email, profiles, story, links, money, documents)"
  local -a enrich_args=("$CASE_DIR")
  (( offline )) && enrich_args+=(--offline)
  "$PY" "$SCRIPT_DIR/enrich.py" "${enrich_args[@]}" || warn "extra checks failed; continuing"

  if compgen -G "$CASE_DIR/input/chat.*" >/dev/null; then
    info "Chat analysis"
    local -a chat_args=("$CASE_DIR")
    if (( llm )); then
      chat_args+=(--llm)
      echo "    Sending the conversation to the Anthropic API for review (--llm)."
    fi
    "$PY" "$SCRIPT_DIR/chat.py" "${chat_args[@]}" || warn "chat analysis failed; continuing"
  fi
  # Profile pictures found online land in images/, so refresh EXIF for them too.
  if have exiftool && compgen -G "$CASE_DIR/images/*.*" >/dev/null; then
    exiftool -json -a -u "$CASE_DIR"/images/*.* >"$R/exif.json" 2>>"$R/exif.log"
  fi

  # Dashboard (also flips images, hashes evidence, cross-checks other cases)
  info "Building dashboard"
  "$PY" "$SCRIPT_DIR/dashboard.py" "$CASE_DIR" || die "dashboard build failed"
  ok "$CASE_DIR/dashboard.html"
  if is_wsl && have wslpath; then echo "    Windows path: $(wslpath -w "$CASE_DIR/dashboard.html")"; fi
  (( no_open )) || open_file "$CASE_DIR/dashboard.html"
}

twilio_lookup() {
  local phone="$1" region="$2" R="$3" e164 code start
  e164="$("$(report_python)" -c '
import sys
try:
    import phonenumbers
    n = phonenumbers.parse(sys.argv[1], sys.argv[2])
    print(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164))
except Exception:
    pass' "$phone" "$region")"
  if [[ -z "$e164" ]]; then
    local digits="${phone//[^0-9+]/}"
    [[ "$digits" == +* ]] && e164="$digits"
  fi
  [[ -n "$e164" ]] || { warn "could not format $phone for Twilio"; log_run twilio error 0 "unparseable number"; return; }

  info "Twilio Lookup: $e164"
  start=$(date +%s)
  # Credentials go through curl's stdin config so they never show up in the process list.
  code="$(printf 'user = "%s:%s"\n' "$TW_SID" "$TW_TOKEN" | curl -sS -K - -G \
    "https://lookups.twilio.com/v2/PhoneNumbers/${e164/+/%2B}" \
    --data-urlencode "Fields=line_type_intelligence,caller_name" \
    -o "$R/twilio.json" -w '%{http_code}' 2>"$R/twilio.log")"
  if [[ "$code" == "200" ]]; then
    ok "Twilio: $(jq -r '[.line_type_intelligence.type, .caller_name.caller_name] | map(select(. != null)) | join(", ")' "$R/twilio.json" 2>/dev/null)"
    log_run twilio ok "$(( $(date +%s) - start ))" "HTTP 200"
  else
    local msg; msg="$(jq -r '.message // empty' "$R/twilio.json" 2>/dev/null)"
    warn "Twilio returned HTTP ${code:-none} ${msg}"
    log_run twilio error "$(( $(date +%s) - start ))" "HTTP ${code:-none} ${msg}"
    mv -f "$R/twilio.json" "$R/twilio-error.json" 2>/dev/null || true
  fi
}

cmd_report() {
  [[ -n "${1:-}" ]] || die "usage: $0 report CASE | --all"
  if [[ "$1" == "--all" ]]; then
    "$(report_python)" "$SCRIPT_DIR/dashboard.py" --all "$CASES_HOME" || die "rebuild failed"
    return
  fi
  CASE_DIR="$CASES_HOME/$(slugify "$1")"
  [[ -f "$CASE_DIR/case.json" ]] || die "no such case: $CASE_DIR"
  "$(report_python)" "$SCRIPT_DIR/dashboard.py" "$CASE_DIR" && ok "$CASE_DIR/dashboard.html"
}

cmd_compare() {
  [[ -d "$CASES_HOME" ]] || die "no cases yet"
  info "Rebuilding every case and cross-checking"
  "$(report_python)" "$SCRIPT_DIR/dashboard.py" --all "$CASES_HOME" || die "compare failed"
  ok "$CASES_HOME/overview.html"
  [[ "${1:-}" == "--no-open" ]] || open_file "$CASES_HOME/overview.html"
}

cmd_open() {
  [[ -n "${1:-}" ]] || die "usage: $0 open CASE"
  local f="$CASES_HOME/$(slugify "$1")/dashboard.html"
  [[ -f "$f" ]] || die "no dashboard at $f (run report first)"
  open_file "$f"
}

cmd_list() {
  [[ -d "$CASES_HOME" ]] || { echo "no cases yet"; return; }
  local d
  for d in "$CASES_HOME"/*/; do
    [[ -f "$d/case.json" ]] || continue
    jq -r '"\(.id)\t\(.updated // .created)\t\((.usernames // []) | join(","))\t\(.name // "")"' "$d/case.json"
  done | if have column; then column -t -s $'\t'; else cat; fi
}

case "${1:-}" in
  setup) shift; cmd_setup "$@" ;;
  twilio-setup) shift; cmd_twilio_setup ;;
  doctor) shift; cmd_doctor ;;
  run) shift; cmd_run "$@" ;;
  report) shift; cmd_report "$@" ;;
  compare) shift; cmd_compare "$@" ;;
  open) shift; cmd_open "$@" ;;
  list) shift; cmd_list ;;
  ""|-h|--help|help) usage ;;
  *) die "unknown command: $1 (see --help)" ;;
esac
