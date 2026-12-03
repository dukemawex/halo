#!/data/data/com.termux/files/usr/bin/bash
# Halo Competition phone bootstrap (Termux, arm64). Duke's setup for dukemawex/halo.
# Idempotent. Contains NO secrets; it never asks for or stores a token.
# Usage:  bash termux_bootstrap.sh            (DRY_RUN=1 bash termux_bootstrap.sh  to only print what it would do)
# Env:    SKIP_HERMES=1  skip the Hermes install     SKIP_MODAL=1  skip pip install modal
#         HALO_DIR=~/halo  where to clone the fork   GUIDE_BRANCH=phone-guide
set -u

DRY_RUN="${DRY_RUN:-0}"
SKIP_HERMES="${SKIP_HERMES:-0}"
SKIP_MODAL="${SKIP_MODAL:-0}"
PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
HALO_DIR="${HALO_DIR:-$HOME/halo}"
GUIDE_DIR="$HOME/halo-guide"
FORK_URL="https://github.com/dukemawex/halo.git"
UPSTREAM_URL="https://github.com/whitecircle/halo.git"
GUIDE_BRANCH="${GUIDE_BRANCH:-phone-guide}"
RAW="https://raw.githubusercontent.com/dukemawex/halo/${GUIDE_BRANCH}/guides"
HERMES_KEY_URL="https://hermes-assets.nousresearch.com/releases/termux/canary/key.asc"
HERMES_FPR="C572B5FDD1A29CCFA9A912B6840B0848E139156D"
HERMES_REPO_LINE="https://hermes-assets.nousresearch.com/releases/termux/canary hermes-canary main"
WARN=()

say()  { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; WARN+=("$*"); }
run()  { if [ "$DRY_RUN" = 1 ]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi; }

# --- 0. sanity -------------------------------------------------------------------------------------------
say "Checking environment"
case "$PREFIX" in
  *com.termux*) ;;
  *) if [ "$DRY_RUN" = 1 ]; then warn "not running in Termux (dry-run continues)"; else
       echo "This script is for Termux (F-Droid build). PREFIX=$PREFIX" >&2; exit 1; fi ;;
esac
ARCH="$(uname -m)"
if [ "$ARCH" != "aarch64" ] && [ "$ARCH" != "arm64" ]; then
  warn "CPU is $ARCH; the Hermes Termux package supports aarch64 only. Hermes will be skipped."
  SKIP_HERMES=1
fi

# --- 1. base packages ------------------------------------------------------------------------------------
say "Installing base packages (git, gh, python, curl, gnupg, openssh, jq, ripgrep)"
run pkg update -y
run pkg install -y git gh python curl gnupg openssh jq ripgrep nano less
run termux-wake-lock 2>/dev/null || true

# --- 2. Python tools: hf CLI, modal ----------------------------------------------------------------------
say "Installing huggingface_hub (hf CLI)"
run python -m pip install --upgrade pip
if ! run python -m pip install --upgrade huggingface_hub pyyaml; then
  warn "pip install huggingface_hub failed. Try: pkg install python-pip; or use proot-distro Debian (see guide 5.3)."
fi
if [ "$SKIP_MODAL" != 1 ]; then
  say "Installing modal (UNVERIFIED on Termux: gRPC wheels may need a build)"
  if ! run python -m pip install --upgrade modal; then
    warn "pip install modal failed on Termux. Fallback: pkg install proot-distro; proot-distro install debian; proot-distro login debian; apt install -y python3-pip git curl; pip install -U modal huggingface_hub"
  fi
fi

# --- 3. clone the fork (competition branch) ---------------------------------------------------------------
say "Cloning $FORK_URL (branch competition) into $HALO_DIR"
if [ -d "$HALO_DIR/.git" ]; then
  echo "Already cloned: $HALO_DIR (leaving it alone)"
else
  run git clone --branch competition --single-branch "$FORK_URL" "$HALO_DIR" \
    || warn "clone failed; check network/storage and re-run"
fi
if [ -d "$HALO_DIR/.git" ] && [ "$DRY_RUN" != 1 ]; then
  git -C "$HALO_DIR" remote get-url fork >/dev/null 2>&1 || git -C "$HALO_DIR" remote rename origin fork
  git -C "$HALO_DIR" remote get-url origin >/dev/null 2>&1 || git -C "$HALO_DIR" remote add origin "$UPSTREAM_URL"
  # 'origin' is whitecircle/halo (read-only, for 'git fetch origin competition'); pushes go to 'fork' only.
  git -C "$HALO_DIR" remote set-url --push origin DISABLED_never_push_to_upstream
  git -C "$HALO_DIR" config user.name  >/dev/null 2>&1 || warn "set your git identity: git config --global user.name 'Duke'; git config --global user.email '<YOUR_EMAIL>'"
  git -C "$HALO_DIR" branch --set-upstream-to=fork/competition competition >/dev/null 2>&1 || true
fi

# --- 4. guide + per-track prompts -------------------------------------------------------------------------
say "Fetching the guide into $GUIDE_DIR and splitting out the Hermes prompts"
run mkdir -p "$GUIDE_DIR/prompts"
if [ "$DRY_RUN" != 1 ]; then
  if curl -fsSL "$RAW/halo_all_tracks_termux_hermes.md" -o "$GUIDE_DIR/GUIDE.md"; then
    # fenced blocks that start with ```prompt:<id> become prompts/<id>.txt
    awk -v dir="$GUIDE_DIR/prompts" '
      /^```prompt:/ { id=substr($0, 11); gsub(/[^A-Za-z0-9_-]/, "", id); out=dir "/" id ".txt"; printf "" > out; inb=1; next }
      /^```/ && inb { inb=0; close(out); next }
      inb { print >> out }
    ' "$GUIDE_DIR/GUIDE.md"
    ls "$GUIDE_DIR/prompts"
  else
    warn "could not download the guide from $RAW (is branch $GUIDE_BRANCH public?)"
  fi
  [ -f "$GUIDE_DIR/STATE.md" ] || printf '# Halo STATE (append one line per step)\n' > "$GUIDE_DIR/STATE.md"
fi

# --- 5. Hermes Agent (Termux canary APT repo; officially flagged broken) ----------------------------------
if [ "$SKIP_HERMES" = 1 ]; then
  say "Skipping Hermes (SKIP_HERMES=1 or non-arm64)"
else
  say "Installing Hermes Agent (canary channel). The official page says Termux is currently broken: be ready for the fallbacks in the guide (5.4)."
  KEYDIR="$PREFIX/etc/apt/keyrings"; KEY="$KEYDIR/hermes-agent.asc"
  run mkdir -p "$KEYDIR"
  if [ "$DRY_RUN" = 1 ]; then
    echo "[dry-run] download $HERMES_KEY_URL, require fingerprint $HERMES_FPR, add apt source, pkg install hermes-agent"
  elif curl -fsSL "$HERMES_KEY_URL" -o "$KEY"; then
    GOT="$(gpg --show-keys --with-colons "$KEY" 2>/dev/null | awk -F: '$1=="fpr"{print $10; exit}')"
    if [ "$GOT" = "$HERMES_FPR" ]; then
      printf 'deb [signed-by=%s] %s\n' "$KEY" "$HERMES_REPO_LINE" > "$PREFIX/etc/apt/sources.list.d/hermes-agent.list"
      pkg update -y && pkg install -y hermes-agent \
        || warn "pkg install hermes-agent failed (known: the Termux package may be broken). See guide 5.4 fallbacks."
    else
      rm -f "$KEY"
      warn "Hermes signing key fingerprint MISMATCH (got '$GOT'). Aborted Hermes install. Check the docs page before trusting this repo."
    fi
  else
    warn "could not download the Hermes signing key (repo unreachable?)"
  fi
  if [ "$DRY_RUN" != 1 ] && command -v hermes >/dev/null 2>&1; then
    hermes --version || warn "hermes installed but does not start (known Termux bugs #140080/#158261). Try: hermes doctor; see guide 5.4."
    # Competition rules as a Hermes skill (loaded as /halo-competition)
    SK="$HOME/.hermes/skills/halo-competition"
    mkdir -p "$SK"
    {
      printf -- '---\nname: halo-competition\ndescription: Rules for Duke'"'"'s Halo Competition work (Modal stardukeza only, push only to the fork, no secrets, final_review gate).\n---\n\n'
      cat "$GUIDE_DIR/prompts/rules.txt" 2>/dev/null
    } > "$SK/SKILL.md"
    echo "Installed Hermes skill: $SK/SKILL.md (UNVERIFIED frontmatter format; run: hermes skills list)"
  fi
fi

# --- 6. what to do next (no secrets handled here) ---------------------------------------------------------
say "Next steps (type these yourself; tokens never go in files inside the repo)"
cat <<'NEXT'
  1. gh auth login -h github.com -p https -w
     gh auth refresh -h github.com -s workflow,repo,gist,read:org
  2. hf auth login            # paste a NEW write token for duke01 from huggingface.co/settings/tokens
  3. modal setup              # approve in the phone browser; then:  modal profile current   -> must print: stardukeza
  4. hermes setup             # choose provider; keys go in ~/.hermes/.env (OPENROUTER_API_KEY / NEBIUS_API_KEY ...)
     hermes doctor
  5. cd ~/halo && hermes --tui          # then paste a prompt from ~/halo-guide/prompts/
     or:  hermes -z "$(cat ~/halo-guide/prompts/ft-hf-finish.txt)"
  Guide: less ~/halo-guide/GUIDE.md
  By Fri 4 Dec 22:23 WAT: join Discord + claim credits. Code cutoff: Thu 10 Dec 23:59 WAT.
NEXT

if [ "${#WARN[@]}" -gt 0 ]; then
  say "Warnings (${#WARN[@]})"; printf ' - %s\n' "${WARN[@]}"
fi
echo; echo "Done."
