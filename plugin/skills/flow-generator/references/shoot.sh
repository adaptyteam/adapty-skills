#!/bin/bash
# Preview + screenshot + montage for N screens in ONE tool call, then you Read one image.
#
#   shoot.sh draft.json                                  # the default screen
#   shoot.sh draft.json scr_a scr_b scr_c                # three screens, one strip
#   OUT=/tmp/x shoot.sh draft.json scr_a                 # choose the output dir
#   DEVICE=iphone-se-3 shoot.sh draft.json scr_a         # a short phone (375x667)
#   DEVICE=google-pixel-9 shoot.sh draft.json scr_a      # a tall phone (412x924)
#   DEVICE=iphone-duo ORIENTATION=landscape shoot.sh draft.json scr_a   # turned (default portrait)
#   LOCALE=de shoot.sh draft.json scr_a                  # another language (the page draws one)
#   APPEARANCE=dark shoot.sh draft.json scr_a            # the dark appearance (the page draws light)
#   SAMPLES=samples.json shoot.sh draft.json scr_a       # sample prices, inputs, region, language; render only
#   SETTLED=1 shoot.sh draft.json scr_a                  # after On Appear: what it shows drawn shown
#   APP=<app uuid> shoot.sh draft.json scr_a             # draw fonts the publish has not copied in yet
#   CHROME=/path/to/browser shoot.sh draft.json scr_a    # any Chromium-based browser
#   TIME_LIMIT=900 shoot.sh draft.json scr_a ...         # seconds before it stops (default 300)
#
# Renders go next to the config, unless the config sits inside a git work tree -- an app repo,
# usually -- in which case they go to $TMPDIR/adapty-flow-shots, so no PNG lands in the user's
# working tree. OUT= always wins.
#
# Prints the path of the strip to open. That is the only thing you need from it -- read the path
# it prints rather than guessing the name: every output carries an 8-char signature of the
# CONFIG'S CONTENT and of SAMPLES (shot-<sig>-<screen>.png), so re-rendering after an edit writes a new file
# instead of overwriting the old one, and a render of superseded bytes is identifiable on sight.
#
# Two routes, the first that works:
#   1. preview-with-playwright.mjs, through the render page's file input, all screens in one
#      browser launch: a few seconds a screen, no URL length limit, anything the page draws over
#      the screen hidden, and a screen that scrolls shown at every scroll position. It needs
#      playwright-core in ~/.cache/adapty-flow-playwright, installed here once when npm is
#      there; it drives the installed browser and downloads none. PLAYWRIGHT=0 skips it.
#   2. The browser's own --screenshot of the `flows config preview` URL: ~18 s of cold start a
#      screen, and it cannot hide what the page draws over the screen.
#
# Each screen prints a line as it starts and as it lands. Every finished PNG is kept: a run that
# hits TIME_LIMIT, or is stopped, names what it rendered and what it did not.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"   # -P: a symlinked install resolves to the real files
CFG="${1:?usage: shoot.sh <config.json> [screen-id ...]}"; shift || true
SCREENS="$*"
if [ -z "${OUT:-}" ]; then
  if git -C "$(dirname "$CFG")" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    OUT="${TMPDIR:-/tmp}"; OUT="${OUT%/}/adapty-flow-shots"
  else
    OUT="$(dirname "$CFG")"
  fi
fi
BUDGET="${BUDGET:-8000}"
TIME_LIMIT="${TIME_LIMIT:-300}"
# 520 wide, not the phone's own 430: the render page centres its phone frame with a margin, so at
# 430 the frame starts ~55px in and its right edge is cut off, which reads as a layout overflow.
# A named device can be taller than the default frame (google-pixel-9 is 924pt), and a window
# shorter than the frame crops it, so a device run gets a taller window.
DEVICE="${DEVICE:-}"
# A landscape frame is wider than it is tall, so a turned run swaps the window.
ORIENTATION="${ORIENTATION:-portrait}"
case "$ORIENTATION" in portrait|landscape) ;; *) echo "shoot: ORIENTATION is portrait or landscape, not $ORIENTATION" >&2; exit 2 ;; esac
if [ "$ORIENTATION" = landscape ]; then WINDOW="${WINDOW:-1100,700}"
elif [ -n "$DEVICE" ]; then WINDOW="${WINDOW:-520,1100}"; else WINDOW="${WINDOW:-520,900}"; fi
DEVFLAG="${DEVICE:+--device $DEVICE}"; DEVTAG="${DEVICE:+-$DEVICE}"
ORIFLAG=""; ORITAG=""
[ "$ORIENTATION" = landscape ] && { ORIFLAG="--orientation landscape"; ORITAG="-landscape"; }
LOCALE="${LOCALE:-}"
case "${APPEARANCE:-light}" in light) DARK="" ;; dark) DARK=1 ;;
  *) echo "shoot: APPEARANCE takes light or dark, not $APPEARANCE" >&2; exit 2 ;; esac
SETTLED="${SETTLED:-}"; [ "$SETTLED" = 0 ] && SETTLED=""
LOCTAG="${LOCALE:+-$LOCALE}${DARK:+-dark}${SETTLED:+-settled}"
# SAMPLES: a JSON object of sample values (`previewValues` keys), laid over the config's own map in
# the render only, so the file the user saves never holds a price a phone would not show.
SAMPLES="${SAMPLES:-}"
if [ -n "$SAMPLES" ]; then
  [ -f "$SAMPLES" ] || { echo "shoot: SAMPLES=$SAMPLES is not a file" >&2; exit 2; }
  SAMPLES="$(cd "$(dirname "$SAMPLES")" && pwd)/$(basename "$SAMPLES")"
fi
[ -f "$CFG" ] || { echo "shoot: no such file: $CFG" >&2; exit 2; }
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ABS_CFG="$(cd "$(dirname "$CFG")" && pwd)/$(basename "$CFG")"

# Every output is named after a signature of the CONFIG'S CONTENT, not just the screen id: two
# configs of the same screen cannot overwrite each other, and a render of superseded bytes -- an
# orphaned browser from a killed run can still write one -- carries the old signature, so it can
# never be mistaken for the current one. SAMPLES are part of what is drawn, so they are signed too.
# `cksum` is the fallback so this never fails the run.
if command -v shasum >/dev/null 2>&1; then
  CFGSIG=$(cat "$CFG" ${SAMPLES:+"$SAMPLES"} | shasum -a 256 | cut -c1-8)
elif command -v sha256sum >/dev/null 2>&1; then
  CFGSIG=$(cat "$CFG" ${SAMPLES:+"$SAMPLES"} | sha256sum | cut -c1-8)
else
  CFGSIG=$(cat "$CFG" ${SAMPLES:+"$SAMPLES"} | cksum | awk '{print $1}')
fi

# Python 3 by RUNNING each candidate, never by name: on Windows `python3` is usually the Microsoft
# Store stub, which is on PATH, prints an install hint and fails. PYTHON= wins.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3 python "py -3"; do
    if $c -X utf8 -c 'import sys; sys.exit(sys.version_info[0] != 3)' >/dev/null 2>&1; then PY="$c -X utf8"; break; fi
  done
fi
[ -n "$PY" ] || { echo "shoot: no Python 3 found (tried python3, python, py -3) — set PYTHON=/path" >&2; exit 2; }

# Windows (Git Bash, MSYS, Cygwin) differs in three places below: where the browser lives, the
# path it is handed, and how long a command line may be.
WIN=0
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) WIN=1 ;; esac
LINUX=0
case "$(uname -s)" in Linux*) LINUX=1 ;; esac

png_for() {  # $1 = screen id or __default__
  if [ "$1" = "__default__" ]; then echo "$OUT/shot-$CFGSIG$LOCTAG$DEVTAG$ORITAG.png"
  else echo "$OUT/shot-$CFGSIG-$1$LOCTAG$DEVTAG$ORITAG.png"; fi
}

[ -n "$SCREENS" ] || SCREENS="__default__"
TOTAL=$(echo $SCREENS | wc -w | tr -d ' ')
# `shots` is one path per line: a space-separated list split a folder path with spaces in it.
NL='
'
shots=""; n=0; done_ids=""; CHILD=""

# The strip, or the one image, and the line that says which. Called at the end and when stopped.
finish() {  # $1 = exit code
  local rc="${1:-0}" old_ifs="$IFS"
  if [ "$n" -eq 0 ]; then echo "shoot: nothing rendered" >&2; exit "${1:-1}"; fi
  # The moment phase 4's native check is due is the last look before the ask, so the cue rides here.
  echo; echo "Once these look right, and before the ask: one native check of each screen you built or whose layout you changed, with native-check.sh (SKILL.md, The native check)."
  if [ "$n" -eq 1 ]; then
    echo; echo "LOOK AT: ${shots#"$NL"}"
  else
    # The screen list is in the name: a second call on the same config with other screens makes
    # its own strip instead of overwriting the first.
    strip="$OUT/strip-$CFGSIG-$(printf '%s' "$SCREENS" | cksum | awk '{print $1}')$LOCTAG$DEVTAG$ORITAG.png"
    IFS="$NL"; set -f; set -- ${shots#"$NL"}; set +f; IFS="$old_ifs"
    $PY "$HERE/montage.py" "$strip" "$@" >/dev/null
    # The path ends its line, so a script that takes the line after "LOOK AT: " gets a file.
    echo; echo "$n screens, left to right in the order given:"; echo "LOOK AT: $strip"
  fi
  exit "$rc"
}

not_done() {
  local left=""
  for s in $SCREENS; do case " $done_ids " in *" $s "*) ;; *) left="$left $s" ;; esac; done
  echo "${left# }"
}

# A tool timeout or a Ctrl-C must not lose the whole batch: the finished PNGs stay on disk, so
# the run says what landed and what did not, and still makes the strip.
on_signal() {
  trap - TERM INT HUP
  if [ -n "$CHILD" ]; then
    command -v pkill >/dev/null 2>&1 && pkill -TERM -P "$CHILD" 2>/dev/null
    kill -TERM "$CHILD" 2>/dev/null
  fi
  [ -n "${PWLIST:-}" ] && [ -s "$PWLIST" ] && collect_pw
  echo "shoot: stopped after ${SECONDS}s. Not rendered: $(not_done)" >&2
  echo "       Every finished render is kept. Run the rest on their own, in the background." >&2
  finish 143
}
trap on_signal TERM INT HUP

# --- Fonts uploaded since the last publish, for both routes ------------------------------------
# An uploaded font draws only from its `_meta.fonts` entry, which the publish fills. Before that the
# page draws a fallback serif. With APP= both routes render from a copy holding the entries the
# publish would write (render-fonts.py); the config the caller saves is never touched.
RBASE="$ABS_CFG"
FONTREFS="$($PY "$HERE/render-fonts.py" --missing "$ABS_CFG" 2>/dev/null | tr '\n' ' ')"
if [ -n "${FONTREFS// /}" ]; then
  if [ -n "${APP:-}" ]; then
    FONTS_CLI=${ADAPTY:-}
    if [ -z "$FONTS_CLI" ] && command -v adapty >/dev/null 2>&1; then FONTS_CLI="adapty"; fi
    FONTS_JSON="$OUT/fonts-$CFGSIG.json"
    if [ -n "$FONTS_CLI" ] && $FONTS_CLI fonts list --app "$APP" --json > "$FONTS_JSON" 2>/dev/null \
       && $PY "$HERE/render-fonts.py" "$ABS_CFG" "$FONTS_JSON" "$OUT/fonts-$CFGSIG.render.json"; then
      RBASE="$OUT/fonts-$CFGSIG.render.json"
    else
      echo "shoot: could not read the app's fonts; font(s) ${FONTREFS% } render in a fallback face" >&2
    fi
  else
    echo "shoot: font(s) ${FONTREFS% } have no _meta.fonts entry until a publish, so they render in a fallback" >&2
    echo "       face here. Pass APP=<app uuid> to draw them from the app's uploaded fonts." >&2
  fi
fi

# --- Route 1: the file input, through preview-with-playwright.mjs -----------------------------

PW_DIR="${PW_DIR:-$HOME/.cache/adapty-flow-playwright}"
have_pw() { [ -d "$PW_DIR/node_modules/playwright-core" ] || [ -d "$PW_DIR/node_modules/playwright" ]; }

collect_pw() {  # read the paths the script printed; a scroll view replaces its screen's shot
  local line prev=""
  shots=""; n=0; done_ids=""
  while IFS= read -r line; do
    [ -s "$line" ] || continue
    case "$line" in
      *-scroll.png) shots="${shots%"$NL$prev"}$NL$line"; prev="$line" ;;
      *) shots="$shots$NL$line"; prev="$line"; n=$((n+1)) ;;
    esac
  done < "$PWLIST"
  for s in $SCREENS; do
    grep -qxF "$(png_for "$s")" "$PWLIST" && done_ids="$done_ids $s"
  done
}

if [ "${PLAYWRIGHT:-1}" != 0 ] && command -v node >/dev/null 2>&1; then
  if ! have_pw && command -v npm >/dev/null 2>&1; then
    echo "   (installing playwright-core once into $PW_DIR; it drives your installed browser and downloads none)" >&2
    npm i --prefix "$PW_DIR" playwright-core --silent --no-audit --no-fund >/dev/null 2>&1 \
      || echo "   (could not install playwright-core; using the browser's own screenshot instead)" >&2
  fi
  if have_pw; then
    PWLIST="$OUT/.shoot-$CFGSIG-$$.list"; : > "$PWLIST"
    args=(--config "$RBASE" --time-limit "$TIME_LIMIT")
    [ -n "$DEVICE" ] && args+=(--device "$DEVICE")
    [ -n "$LOCALE" ] && args+=(--locale "$LOCALE")
    [ -n "$DARK" ] && args+=(--appearance dark)
    [ -n "$SETTLED" ] && args+=(--settled)
    [ -n "$SAMPLES" ] && args+=(--preview-values "$SAMPLES")
    [ "$ORIENTATION" = landscape ] && args+=(--orientation landscape)
    if [ "$SCREENS" = "__default__" ]; then
      args+=(--out "$(png_for __default__)")
    else
      for s in $SCREENS; do args+=(--screen "$s"); done
      args+=(--out "$OUT/shot-$CFGSIG-{screen}$LOCTAG$DEVTAG$ORITAG.png")
    fi
    # In the background and waited on, so a signal reaches the trap above at once.
    ( cd "$PW_DIR" && exec node "$HERE/preview-with-playwright.mjs" "${args[@]}" ) > "$PWLIST" &
    CHILD=$!
    wait "$CHILD"; rc=$?
    CHILD=""
    collect_pw
    rm -f "$PWLIST"; PWLIST=""
    [ "$rc" = 2 ] && exit 2                       # a bad LOCALE, SAMPLES or config; the script said why
    if [ "$n" -gt 0 ]; then
      printf '%s\n' "${shots#"$NL"}" | while IFS= read -r s; do echo "   rendered -> $s"; done
      [ "$rc" = 0 ] && finish 0
      echo "   not rendered: $(not_done) (the reason is above)" >&2
      finish 1
    fi
    # 3 is no browser that starts, 4 a page that never drew anything (it did not load, or did not
    # take the file): the URL route below is a different way into the same page, so try it. Any
    # other failure is the page's own verdict on the request, which that route would only repeat;
    # a code above 128 is a kill (a crash, out of memory), not a verdict, so it takes that route.
    case "$rc" in
      3|4) ;;
      0) echo "   the file-input script exited 0 but wrote no PNG: node did not run it as the main script" \
              "($HERE/preview-with-playwright.mjs)" >&2; exit 1 ;;
      *) if [ "$rc" -gt 128 ]; then
           echo "   the file-input script was killed (exit $rc) before it wrote a PNG" >&2
         else
           echo "shoot: the file-input script failed (exit $rc) and rendered nothing; its own" \
                "message, if it printed one, is above. PLAYWRIGHT=0 takes the URL route instead" >&2
           exit 1
         fi ;;
    esac
    echo "   the file-input route rendered nothing; trying the browser's own screenshot of the preview URL" >&2
  fi
fi

# --- Route 2: the browser's own --screenshot of the preview URL --------------------------------

win_dir() { [ "$WIN" = 1 ] && [ -n "$1" ] && cygpath -u "$1" 2>/dev/null; }
PF="$(win_dir 'C:\Program Files')"; PF86="$(win_dir 'C:\Program Files (x86)')"
LAD="$(win_dir "${LOCALAPPDATA:-}")"

CHROME="${CHROME:-}"
if [ -z "$CHROME" ]; then
  # Any Chromium-based browser takes the same flags. Chrome first, then the others people have
  # instead of it; a Windows path is skipped where there is no Windows.
  for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
           "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" \
           "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
           "/Applications/Chromium.app/Contents/MacOS/Chromium" \
           "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi" \
           "/Applications/Opera.app/Contents/MacOS/Opera" \
           "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
           "$HOME/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
           google-chrome google-chrome-stable chromium chromium-browser microsoft-edge \
           microsoft-edge-stable brave-browser brave vivaldi vivaldi-stable opera /snap/bin/chromium \
           "$PF/Google/Chrome/Application/chrome.exe" \
           "$PF86/Google/Chrome/Application/chrome.exe" \
           "$LAD/Google/Chrome/Application/chrome.exe" \
           "$PF86/Microsoft/Edge/Application/msedge.exe" \
           "$PF/Microsoft/Edge/Application/msedge.exe" \
           "$PF/BraveSoftware/Brave-Browser/Application/brave.exe" \
           "$LAD/BraveSoftware/Brave-Browser/Application/brave.exe" \
           "$LAD/Chromium/Application/chrome.exe" \
           "$LAD/Vivaldi/Application/vivaldi.exe"; do
    case "$c" in /Google/*|/Microsoft/*|/BraveSoftware/*|/Chromium/*|/Vivaldi/*) continue ;; esac
    if [ -x "$c" ] || command -v "$c" >/dev/null 2>&1; then CHROME="$c"; break; fi
  done
fi
# The CLI is the one SKILL.md phase 1 resolved: pass it as ADAPTY, or have `adapty` on PATH. This
# script never launches a package itself, so what runs is always the CLI the run already chose.
ADAPTY_BIN=${ADAPTY:-}
if [ -z "$ADAPTY_BIN" ] && command -v adapty >/dev/null 2>&1; then ADAPTY_BIN="adapty"; fi
if [ -z "$ADAPTY_BIN" ]; then
  echo "shoot: no Adapty CLI. Install it (npm install -g adapty) or pass the command: ADAPTY='npx --yes adapty@latest' shoot.sh ..." >&2
  exit 2
fi

if [ -n "$CHROME" ] && ! [ -x "$CHROME" ] && ! command -v "$CHROME" >/dev/null 2>&1; then
  echo "shoot: CHROME=$CHROME is not a browser that runs here." >&2
  CHROME=""; NOBROWSER=1
fi
if [ -z "$CHROME" ]; then
  [ "${NOBROWSER:-}" = 1 ] || echo "shoot: no Chromium-based browser found (looked for Chrome, Edge, Brave, Chromium, Vivaldi, Opera)." >&2
  echo "       Set CHROME to any Chromium-based browser, e.g." >&2
  echo "       CHROME='/Applications/Brave Browser.app/Contents/MacOS/Brave Browser' shoot.sh ..." >&2
  # Nothing renders here, but the CLI's preview links open in any browser and on a phone:
  # hand them to the user, who looks instead. They show the config as it is, in its default
  # language, with no SAMPLES.
  echo "       Nothing was rendered. Give the user these links to open (the config as it is):" >&2
  for s in ${SCREENS:-__default__}; do
    if [ "$s" = "__default__" ]; then link=$($ADAPTY_BIN flows config preview "$CFG" $DEVFLAG $ORIFLAG 2>&1)
    else link=$($ADAPTY_BIN flows config preview "$CFG" --screen "$s" $DEVFLAG $ORIFLAG 2>&1); fi
    case "$link" in
      http*) echo "       $s: $link" ;;
      *) echo "       $s: no link: $(printf '%s' "$link" | head -1)" ;;
    esac
  done
  exit 2
fi

# On Linux a container usually runs as root, where Chrome refuses to start without --no-sandbox,
# and gives /dev/shm 64MB, where its renderer crashes. Both fail silently through --screenshot:
# no file, nothing said. Playwright passes the same two flags by default.
LINUX_FLAGS=""
[ "$LINUX" = 1 ] && LINUX_FLAGS="--no-sandbox --disable-dev-shm-usage"


# A copy made by preview-with-playwright.mjs, which owns the config copies (it needs no browser
# for this). LOCALE renders that language, SAMPLES lays sample values over the config's own; the
# long-URL fallback below drops previews and every language but the one drawn. A copy that holds
# SAMPLES goes to a temporary folder deleted on exit, never next to the user's config: imported by
# mistake, it would put sample prices on the Flow Builder canvas.
copy_config() {  # $1 = source, $2 = dest, rest = options
  local src="$1" dst="$2"; shift 2
  command -v node >/dev/null 2>&1 || { echo "shoot: making a config copy needs node, which runs the Adapty CLI" >&2; return 1; }
  node "$HERE/preview-with-playwright.mjs" --config "$src" "$@" --save-config "$dst" >/dev/null
}
COPYDIR="$OUT"
[ -n "$SAMPLES" ] && COPYDIR="$(mktemp -d "${TMPDIR:-/tmp}/adapty-shoot-samples.XXXXXX")"
RCFG="$RBASE"
if [ -n "$LOCALE$SAMPLES$DARK$SETTLED" ]; then
  RCFG="$COPYDIR/render-$CFGSIG$LOCTAG.json"
  copy_config "$RBASE" "$RCFG" ${LOCALE:+--locale "$LOCALE"} ${DARK:+--appearance dark} ${SETTLED:+--settled} \
    ${SAMPLES:+--preview-values "$SAMPLES"} || exit 2
fi

# One launch, watchdogged -- and it returns the moment the PNG is complete rather than waiting for
# the browser to exit. A browser hangs often enough that an unguarded call costs a whole turn; and
# a COLD first launch can spend ~130 s inside Google's own updater before painting anything, so
# the watchdog stays generous. Polling for the file is what makes that free: you only wait the
# full time when nothing lands at all. Sets SHOT_END to done, exited or timeout.
CHROME_LOG="$(mktemp "${TMPDIR:-/tmp}/adapty-shoot-log.XXXXXX")"
trap 'rm -f "$CHROME_LOG"; [ "$COPYDIR" = "$OUT" ] || rm -rf "$COPYDIR"' EXIT
shoot_one() {  # $1 = url, $2 = out png, $3 = budget ms, $4 = watchdog s
  # The browser writes to a per-run temp name and the result is MOVED into place only once it is
  # complete, so an orphan from a killed run can never write the real name, and the real name never
  # exists half-written. The temp MUST end in .png: --screenshot writes NOTHING, silently, for a
  # path with any other extension.
  rm -f "$2"
  tmp="${2%.png}.partial.$$.png"; rm -f "$tmp"
  # On Windows the browser is a native program: hand it a C:\ path, not a /tmp one it cannot
  # resolve, and its own throwaway profile, so it cannot pass the job to a window the user already
  # has open and exit at once with nothing written.
  shot="$tmp"; profile=""
  if [ "$WIN" = 1 ]; then
    shot="$(cygpath -w "$tmp")"
    profile="$(mktemp -d "${TMPDIR:-/tmp}/adapty-chrome.XXXXXX")"
  fi
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars $LINUX_FLAGS \
    --window-size="$WINDOW" --virtual-time-budget="$3" \
    ${profile:+--user-data-dir="$(cygpath -w "$profile")"} \
    --screenshot="$shot" "$1" >/dev/null 2>"$CHROME_LOG" &
  c=$!; CHILD=$c
  ticks=$(( $4 * 2 )); waited=0; last=-1; SHOT_END=timeout
  while [ "$waited" -lt "$ticks" ]; do
    kill -0 "$c" 2>/dev/null || { SHOT_END=exited; break; }
    # Test first: `wc -c <"$tmp"` would leak the shell's own redirect error while it is missing.
    if [ -f "$tmp" ]; then sz=$(wc -c <"$tmp" | tr -d ' '); else sz=0; fi
    # Non-empty AND unchanged since the last poll: the browser has finished writing.
    if [ "$sz" -gt 0 ] && [ "$sz" = "$last" ]; then SHOT_END=done; break; fi
    last="$sz"
    waited=$((waited + 1))
    sleep 0.5
  done
  # Its helpers first: killing only the main process left renderer and GPU processes running.
  command -v pkill >/dev/null 2>&1 && pkill -9 -P "$c" 2>/dev/null
  kill -9 "$c" 2>/dev/null
  wait "$c" 2>/dev/null
  CHILD=""
  [ -n "$profile" ] && rm -rf "$profile"
  if [ -s "$tmp" ]; then mv -f "$tmp" "$2"; SHOT_END=done; else rm -f "$tmp"; fi
}

# What the browser said on its way out, which is the only clue when it writes nothing.
browser_said() {
  grep -v '^[[:space:]]*$' "$CHROME_LOG" 2>/dev/null | tail -n 4 | cut -c1-220 | sed 's/^/           | /' >&2
}

# Is the render host reachable? When it cannot be resolved or refuses the connection, the browser
# screenshots its own error screen into a perfectly valid PNG. Testing the host directly is
# unambiguous where the pixels are not, names the actual problem, and costs ~0.3 s.
probed=0
host_ok=0          # 1 only when curl actually RAN and the host answered -- not merely "probed"
probe_host() {  # $1 = any URL on the host
  [ "$probed" = 1 ] && return 0
  probed=1
  command -v curl >/dev/null 2>&1 || return 0
  origin=$(printf '%s' "$1" | sed -E 's#^(https?://[^/]+).*#\1#')
  # A 403 or 407 here is a sandbox, a proxy or an allowlist answering for the host: the host
  # itself answers the probe with a page.
  code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$origin") || code=000
  case "$code" in 000|403|407)
    why=""; [ "$code" = 000 ] || why=" (HTTP $code)"
    echo "shoot: the render host $origin is unreachable from here$why." >&2
    echo "       A sandbox, a proxy or a network allowlist that blocks it answers this way: allow" >&2
    echo "       that host for the render, or render where it is reachable. The browser would" >&2
    echo "       screenshot the error page into a valid PNG, so nothing is rendered." >&2
    exit 1 ;;
  esac
  host_ok=1
}

preview_url() {  # $1 = config, $2 = screen
  if [ "$2" = "__default__" ]; then $ADAPTY_BIN flows config preview "$1" $DEVFLAG $ORIFLAG 2>&1
  else $ADAPTY_BIN flows config preview "$1" --screen "$2" $DEVFLAG $ORIFLAG 2>&1; fi
}

i=0; failed_in_a_row=0
for s in $SCREENS; do
  i=$((i+1))
  left=$(( TIME_LIMIT - SECONDS ))
  if [ "$left" -le 0 ]; then
    echo "shoot: TIME_LIMIT of ${TIME_LIMIT}s reached. Not rendered: $(not_done)" >&2
    echo "       Run those on their own, in the background, or raise TIME_LIMIT." >&2
    break
  fi
  echo "[$i/$TOTAL] $s" >&2
  t0=$SECONDS
  png="$(png_for "$s")"
  url="$(preview_url "$RCFG" "$s")"
  case "$url" in
    http*) ;;
    *) echo "shoot: preview failed for $s: $(printf '%s' "$url" | head -2)" >&2; exit 1 ;;
  esac
  # Past ~100K characters the render page draws its own "There's been a glitch" page, which passes
  # the pixel guard as a real screen. Windows caps a whole command line at 32,767 characters.
  if [ "$WIN" = 1 ]; then limit=30000; else limit=100000; fi
  if [ "${#url}" -gt "${URL_LIMIT:-$limit}" ]; then
    # What grows a URL is image previews (thousands of characters each, and the render downloads
    # the full image anyway) and languages the page does not draw. A copy without both draws the
    # same screen; the one layout it can change is a sliding-sheet cover image with a hug height,
    # whose crop is decided from the preview (media.md).
    lean="$COPYDIR/lean-$CFGSIG$LOCTAG.json"
    if [ -s "$lean" ] || {
         dflt=$($PY -c 'import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8")); c=d["config"] if isinstance(d.get("config"),dict) else d
print((c.get("localization") or {}).get("defaultLocale") or "")' "$RCFG" 2>/dev/null)
         copy_config "$RCFG" "$lean" --no-previews ${dflt:+--locale "$dflt"} 2>/dev/null; }; then
      lurl="$(preview_url "$lean" "$s")"
      case "$lurl" in
        http*) if [ "${#lurl}" -le "${URL_LIMIT:-$limit}" ]; then
                 echo "   URL is ${#url} chars — rendering $s from a copy without image previews and other languages" >&2
                 echo "   (same screen; only a sliding-sheet cover image with a hug height can crop differently)" >&2
                 url="$lurl"
               fi ;;
      esac
    fi
  fi
  if [ "${#url}" -gt "${URL_LIMIT:-$limit}" ]; then
    if [ "$WIN" = 1 ]; then   # the command line cannot carry it at all
      echo "   SKIPPED $s — the preview URL is ${#url} characters, longer than a Windows command line." >&2
      echo "           The file-input route has no such limit; install it once and rerun:" >&2
      echo "           npm i --prefix ~/.cache/adapty-flow-playwright playwright-core" >&2
      continue
    fi
    echo "   URL is ${#url} chars even without previews; rendering it anyway. LOOK AT IT: a page" >&2
    echo "   this long has drawn its own error page instead of the screen." >&2
  fi
  probe_host "$url"
  wd=${WATCHDOG:-180}; [ "$wd" -gt "$left" ] && wd=$left
  shoot_one "$url" "$png" "$BUDGET" "$wd"
  if [ "$SHOT_END" = exited ]; then
    # The browser quit on its own and wrote nothing: it could not start or could not run here. A
    # longer wait changes nothing, and neither will the next screen.
    echo "   FAILED  $s — the browser exited without a screenshot. It said:" >&2
    browser_said
    echo "           Browser: $CHROME. Set CHROME to another Chromium-based browser, or install the" >&2
    echo "           file-input route once: npm i --prefix ~/.cache/adapty-flow-playwright playwright-core" >&2
    break
  fi
  if [ ! -s "$png" ]; then
    left=$(( TIME_LIMIT - SECONDS ))
    if [ "$left" -gt 30 ]; then
      # Escalate before concluding anything: on a slow render host an 8 s budget produced no file
      # while 60 s produced a correct screenshot of the same config ~72 s later.
      echo "   slow host? retrying $s at 60s..." >&2
      wd=${WATCHDOG_RETRY:-300}; [ "$wd" -gt "$left" ] && wd=$left
      shoot_one "$url" "$png" 60000 "$wd"
    fi
  fi
  if [ -s "$png" ] && [ "$host_ok" = 1 ] && ! $PY "$HERE/render-measure.py" --sanity "$png" >/dev/null 2>&1 \
     && [ $(( TIME_LIMIT - SECONDS )) -gt 30 ]; then
    # A flat page from a host that answered is often a load hiccup that a second shot clears. The
    # retry goes to its own name, so a retry that lands nothing keeps the first shot.
    echo "   $s came back flat; retrying once (a load hiccup usually clears)" >&2
    again="${png%.png}-again.png"
    wd=${WATCHDOG:-180}; [ "$wd" -gt $(( TIME_LIMIT - SECONDS )) ] && wd=$(( TIME_LIMIT - SECONDS ))
    shoot_one "$url" "$again" "$BUDGET" "$wd"
    if [ -s "$again" ] && $PY "$HERE/render-measure.py" --sanity "$again" >/dev/null 2>&1; then
      mv -f "$again" "$png"; echo "   $s drew on the retry" >&2
    else
      rm -f "$again"
    fi
  fi
  if [ -s "$png" ]; then
    failed_in_a_row=0
    # A non-empty PNG is NOT a render: the browser screenshots its own error page perfectly.
    # `--sanity` flags flatness AND ink confined to one band AND nothing wider than a line of text
    # (render-measure.py records the calibration, and the one case still not separable: a screen
    # made only of text -- the host probe above covers that one).
    if $PY "$HERE/render-measure.py" --sanity "$png" >/dev/null 2>&1; then
      echo "   rendered $s in $((SECONDS - t0))s -> $png"
      shots="$shots$NL$png"; n=$((n+1)); done_ids="$done_ids $s"
    elif [ "$host_ok" = 1 ]; then
      # The host ANSWERED, so this is not the offline error page. A sparse screen and a served
      # error page are not separable by pixels, so keep the file and say both things: renaming it
      # would destroy a correct render. Looking at the PNG is what settles it.
      echo "   rendered $s -> $png  (FLAT — look closely)"
      $PY "$HERE/render-measure.py" --sanity "$png" >&2
      echo "           The host answered, so this is NOT the offline error page. Either the" >&2
      echo "           screen really is this sparse, or the page served an error. LOOK AT IT." >&2
      shots="$shots$NL$png"; n=$((n+1)); done_ids="$done_ids $s"
    else
      bad="$OUT/NOT-A-RENDER-$(basename "$png")"
      mv "$png" "$bad"
      echo "   NOT A RENDER  $s — the PNG is a flat page, almost certainly an error screen:" >&2
      $PY "$HERE/render-measure.py" --sanity "$bad" >&2
      echo "           Renamed so it cannot be mistaken for evidence. Load the preview URL in a" >&2
      echo "           real browser: this is a host/network problem far more often than a config one." >&2
    fi
  else
    failed_in_a_row=$((failed_in_a_row+1))
    echo "   FAILED  $s — no file even at 60s. Load the URL in a REAL browser before blaming the" >&2
    echo "           config: the page can render there while headless yields nothing." >&2
    browser_said
    if [ "$failed_in_a_row" -ge 2 ]; then
      echo "shoot: two screens in a row drew nothing; the render host is too slow from here right now." >&2
      echo "       Not rendered: $(not_done)" >&2
      break
    fi
  fi
done
rm -f "$CHROME_LOG"

finish $([ "$n" -eq "$TOTAL" ] && echo 0 || echo 1)
