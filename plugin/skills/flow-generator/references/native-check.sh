#!/bin/bash
# One native check of one screen: the web preview beside a real iOS and Android render, in one image.
#
#   APP=<app uuid> FLOW=<flow id> native-check.sh draft.json scr_a        # order, wait, compare
#   APP=… FLOW=… RESUME=<render id> native-check.sh draft.json scr_a      # collect an order still running
#   APP=… FLOW=… LOCALE=de native-check.sh draft.json scr_a               # another language
#
# It renders the FILE you pass (unsaved edits included), saves nothing and publishes nothing.
# Each order uses one slot of the account's native render quota, so a call orders at most once
# and never orders again by itself. When to run it: SKILL.md phase 4, "The native check".
#
# Exit codes, and what each one means for you:
#   0  done: open every image after LOOK AT
#   2  usage: a missing argument, file, Python or web preview
#   3  skipped: this run cannot order a render; say so once in the reply, go on with the web preview
#   4  the screen does not build on a platform: fix the place the message names
#   5  busy, limited or still running: wait, never edit the config for this
#   6  the order may exist: do not order this screen again in this run
#
# ADAPTY is the CLI that SKILL.md resolved (`adapty` on PATH otherwise). OUT is where the images go
# (default $TMPDIR/adapty-native-checks). TIMEOUT is the wait in seconds (default 300). DEVICE is the
# web preview's phone (default iphone-17, a current iPhone size).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
CFG="${1:-}"; SCREEN="${2:-}"
if [ -z "$CFG" ] || [ -z "$SCREEN" ]; then
  echo "native-check: usage: APP=<app uuid> FLOW=<flow id> native-check.sh <config.json> <screen-id>" >&2; exit 2
fi
[ -f "$CFG" ] || { echo "native-check: no such file: $CFG" >&2; exit 2; }
# Every skip ends the same way: one line for the reply, and no second order. $1 = why, $2 = the same for the user.
skip() {
  echo "native-check: SKIPPED. $1"
  echo "Say it once, in your final reply, among what was not checked: \"I could not compare it with a real device render: $2. Look at it on a phone before it goes live.\" Do not order it again in this task; go on with the web preview."
  exit 3
}
if [ -z "${APP:-}" ] || [ -z "${FLOW:-}" ]; then
  skip "A native render is ordered for a flow that exists in Adapty, and APP= and FLOW= are not set (a file-only task has none)." "the flow is not in Adapty yet"
fi
TIMEOUT="${TIMEOUT:-300}"
DEVICE="${DEVICE:-iphone-17}"
SHOOT="${SHOOT:-$HERE/shoot.sh}"
T="${TMPDIR:-/tmp}"; OUT="${OUT:-${T%/}/adapty-native-checks}"; OUT="${OUT%/}"
mkdir -p "$OUT" || { echo "native-check: cannot create $OUT" >&2; exit 2; }
OUT="$(cd "$OUT" && pwd)"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3 python "py -3"; do
    if $c -X utf8 -c 'import sys; sys.exit(sys.version_info[0] != 3)' >/dev/null 2>&1; then PY="$c -X utf8"; break; fi
  done
fi
[ -n "$PY" ] || { echo "native-check: no Python 3 found (tried python3, python, py -3) — set PYTHON=/path" >&2; exit 2; }

CLI="${ADAPTY:-}"
if [ -z "$CLI" ] && command -v adapty >/dev/null 2>&1; then CLI="adapty"; fi
[ -n "$CLI" ] || { echo "native-check: no Adapty CLI. Pass the command SKILL.md resolved: ADAPTY='npx --yes adapty@latest' native-check.sh …" >&2; exit 2; }

has_renders() { $1 flows renders --help 2>/dev/null | grep -q 'renders create'; }
if ! has_renders "$CLI"; then
  if has_renders "npx --yes adapty@beta"; then CLI="npx --yes adapty@beta"
  else
    skip "This CLI has no native renders (flows renders), and neither has the beta." "this Adapty CLI cannot order one"
  fi
fi

# Reads a CLI answer (JSON, or an {"error": …} object) and prints lines of fields split by the unit
# separator, so an empty field stays a field. Never fails: an answer it cannot read is "unreadable".
US=$'\x1f'
json_read() {  # $1 = capacity|create|get, stdin = the CLI output
  $PY -c '
import json, sys
S = "\x1f"
what = sys.argv[1]
raw = sys.stdin.read()
def out(*fields):
    print(S.join("" if f is None else " ".join(str(f).split()) for f in fields))
try:
    doc = json.loads(raw[raw.index("{"):])
except Exception:
    out("unreadable", raw[:300]); sys.exit()
err = doc.get("error") if isinstance(doc, dict) else None
if isinstance(err, dict):
    out("error", err.get("status") or err.get("status_code"), err.get("error_code") or err.get("code"), err.get("message"))
elif what == "capacity":
    q = doc.get("queue") or {}; e = doc.get("estimate") or {}; p = doc.get("platforms") or {}
    avail = [k for k, v in p.items() if (v or {}).get("available") is not False]
    out("ok", "blocked" if q.get("blocked") is True else "open", e.get("total_seconds"), ",".join(sorted(avail)))
elif what == "create":
    out("ok", doc.get("id"), doc.get("status"), doc.get("position"))
else:
    files = {f.get("platform"): f.get("path") for f in doc.get("files") or []}
    out("ok", doc.get("id"), doc.get("status"))
    for name, item in sorted((doc.get("platforms") or {}).items()):
        item = item or {}
        error = item.get("error") or {}
        notes = "; ".join("%s: %s" % (w.get("code"), w.get("message")) for w in item.get("warnings") or [])
        out("platform", name, item.get("status"), item.get("sdk_version"), files.get(name),
            ("%s: %s" % (error.get("code"), error.get("message"))) if error else "", notes)
    for miss in doc.get("missing") or []:
        out("missing", miss.get("platform"), miss.get("message"))
' "$1"
}

# One answer line into kind a b c; an empty answer leaves them empty rather than unset.
fields() { kind=""; a=""; b=""; c=""; IFS="$US" read -r kind a b c || true; }

unavailable() {  # $1 = status, $2 = code, $3 = message; exits when this account or sign-in has no renders
  case "$2" in
    flow_native_screenshots_disabled|http_404)
      skip "The server refused the render for this account ($2)." "the server did not accept the order" ;;
    edit_rights_required)
      skip "A native render needs edit rights on this app, and this sign-in only views it." "your sign-in can only view this app, and a company owner or admin can give you edit rights" ;;
  esac
  if [ "$1" = 429 ]; then
    echo "native-check: LIMIT. The account's native render limit is reached ($3). Wait as it says and try once more; never edit the config for this."; exit 5
  fi
}

SIG=$(cksum <"$CFG" | awk '{print $1}')
LOC="${LOCALE:-}"

# 1. Is the service up? Capacity reserves nothing.
if [ -z "${RESUME:-}" ]; then
  fields < <($CLI flows renders capacity "$FLOW" --app "$APP" --json 2>&1 | json_read capacity)
  if [ "$kind" = error ]; then
    unavailable "$a" "$b" "$c"
    echo "native-check: BUSY. The native render service did not answer ($a $b: $c). Try once later; never edit the config for this."; exit 5
  fi
  if [ "$kind" != ok ]; then echo "native-check: BUSY. The capacity answer could not be read: $a. Try once later."; exit 5; fi
  if [ "$a" = blocked ] || [ -z "$c" ]; then
    echo "native-check: BUSY. The native render queue is closed now${b:+ (about ${b}s)}. Try once later; never edit the config for this."; exit 5
  fi
fi

# 2. The web preview of the same file, first: a preview that does not draw costs no order.
SHOT=$(OUT="$OUT" DEVICE="$DEVICE" LOCALE="$LOC" ADAPTY="$CLI" "$SHOOT" "$CFG" "$SCREEN" 2>&1 | sed -n 's/^LOOK AT: //p' | tail -1)
if [ -z "$SHOT" ] || [ ! -f "$SHOT" ]; then
  echo "native-check: the web preview of $SCREEN did not render, so nothing was ordered. Run shoot.sh on it and fix that first." >&2; exit 2
fi

# 3. One order, unless an earlier call left one running.
if [ -n "${RESUME:-}" ]; then
  RID="$RESUME"
else
  fields < <($CLI flows renders create "$FLOW" --app "$APP" --screen "$SCREEN" --config-file "$CFG" ${LOC:+--locale "$LOC"} --json 2>&1 | json_read create)
  if [ "$kind" = error ]; then
    unavailable "$a" "$b" "$c"
    case "$b" in
      flow_lab_not_configured|flow_native_screenshot_transformer_unavailable)
        echo "native-check: BUSY. The native render service is down; nothing was ordered. Try once later; never edit the config for this."; exit 5 ;;
    esac
    case "$c" in *"may have been queued"*)
      echo "native-check: ORDER UNCERTAIN. The order may exist, and its ID was lost. Do not order $SCREEN again in this run; go on with the web preview."; exit 6 ;;
    esac
    echo "native-check: the order was refused ($a $b: $c)."; exit 5
  fi
  if [ "$kind" != ok ] || [ -z "$a" ]; then
    echo "native-check: ORDER UNCERTAIN. The answer carried no render ID. Do not order $SCREEN again in this run; go on with the web preview."; exit 6
  fi
  RID="$a"
fi

# 4. Wait, and save the images into a folder of their own (the CLI takes only a new one). A render
# ID runs past 200 characters, and a folder name stops at 255, so the folder carries its checksum.
DIR="$OUT/native-$SIG-$SCREEN${LOC:+-$LOC}-$(printf '%s' "$RID" | cksum | awk '{print $1}')"
n=0; while [ -e "$DIR${n#0}" ]; do n=$((n + 1)); done; DIR="$DIR${n#0}"
GOT=$($CLI flows renders get "$FLOW" "$RID" --app "$APP" --wait --timeout "${TIMEOUT}s" --output-dir "$DIR" --json 2>&1 | json_read get)
fields < <(printf '%s\n' "$GOT" | head -1)
if [ "$kind" = error ]; then
  unavailable "$a" "$b" "$c"
  echo "native-check: the render could not be read ($a $b: $c). Collect it later: RESUME=$RID native-check.sh $CFG $SCREEN"; exit 5
fi
if [ "$kind" != ok ]; then
  echo "native-check: the render answer could not be read: $a. Collect it later: RESUME=$RID native-check.sh $CFG $SCREEN"; exit 5
fi
case "$b" in
  queued|running)
    echo "native-check: STILL RUNNING after ${TIMEOUT}s. Do not order again; collect it with: RESUME=$RID native-check.sh $CFG $SCREEN"; exit 5 ;;
  cancelled|failed)
    echo "native-check: the render $b on the service's side. Try once later; never edit the config for this."; exit 5 ;;
esac

IOS=""; ANDROID=""; BUILD_FAIL=0
while IFS="$US" read -r kind name status sdk path error warnings; do
  case "$kind" in
    platform)
      label=$([ "$name" = ios ] && echo iOS || echo Android)
      line="$label: $status${sdk:+ (SDK $sdk)}"
      [ -n "$warnings" ] && line="$line. Warnings: $warnings"
      if [ -n "$error" ]; then
        if [ "$status" = technical ]; then line="$line. The service failed on its side ($error), not your config."
        else line="$line. Does not build: $error"; BUILD_FAIL=1; fi
      fi
      echo "$line"
      [ "$name" = ios ] && IOS="$path"
      [ "$name" = android ] && ANDROID="$path" ;;
    missing) echo "$name: image not saved ($status). Collect it again: RESUME=$RID native-check.sh $CFG $SCREEN" ;;
  esac
done < <(printf '%s\n' "$GOT" | tail -n +2)

if [ -z "$IOS" ] && [ -z "$ANDROID" ]; then
  [ "$BUILD_FAIL" = 1 ] && { echo "native-check: no native image: the screen does not build. Fix the place named above."; exit 4; }
  echo "native-check: no native image came back. Try once later; never edit the config for this."; exit 5
fi

# 5. One image: web preview | iOS | Android. A native image is a 3x WebP, and montage.py reads
# PNG only, so each one is redrawn as a PNG at the web preview's height: by the browser shoot.sh
# drives, or by macOS's sips. One that cannot be redrawn leaves the images listed one by one.
SIDE="$OUT/native-$SIG-$SCREEN${LOC:+-$LOC}-side.png"
H=$($PY -c 'import struct, sys; d = open(sys.argv[1], "rb").read(24); print(struct.unpack(">I", d[20:24])[0] if d[:8] == b"\x89PNG\r\n\x1a\n" else "")' "$SHOT" 2>/dev/null)
PW_DIR="${PW_DIR:-$HOME/.cache/adapty-flow-playwright}"
to_png() {  # $1 = a native image, $2 = the PNG to write
  if command -v node >/dev/null 2>&1 && { [ -d "$PW_DIR/node_modules/playwright-core" ] || [ -d "$PW_DIR/node_modules/playwright" ]; }; then
    ( cd "$PW_DIR" && node "$HERE/preview-with-playwright.mjs" --to-png "$1" --out "$2" ${H:+--height "$H"} ) >/dev/null 2>&1 && [ -s "$2" ] && return 0
  fi
  if command -v sips >/dev/null 2>&1; then
    sips -s format png ${H:+--resampleHeight "$H"} "$1" --out "$2" >/dev/null 2>&1 && [ -s "$2" ] && return 0
  fi
  return 1
}
parts=("$SHOT"); names="web preview"; joined=1
add() {  # $1 = label, $2 = the native image
  [ -n "$2" ] || return 0
  names="$names, $1"
  if to_png "$2" "${2%.*}-side.png"; then parts+=("${2%.*}-side.png")
  else case "$2" in *.png) parts+=("$2") ;; *) joined=0 ;; esac; fi
}
add iOS "$IOS"; add Android "$ANDROID"
echo "Products and prices on the native images are placeholders, not the app's. Each native image is one phone a platform: another phone size was checked in the web preview only, and the reply says so."
echo "The web preview here is drawn again at $DEVICE, so an earlier preview shot is no reference: a device difference is only what iOS or Android shows and this web preview does not. A flaw this web preview shows too is your preview miss: fix it, and it is no difference for the note."
if [ "$joined" = 1 ] && $PY "$HERE/montage.py" "$SIDE" "${parts[@]}" >/dev/null 2>&1; then
  echo "Left to right: $names."
  echo "LOOK AT: $SIDE"
else
  echo "These could not be joined into one image. Open every LOOK AT below before you judge: the web preview alone is no native check."
  echo "LOOK AT: $SHOT"
  [ -n "$IOS" ] && echo "LOOK AT: $IOS"
  [ -n "$ANDROID" ] && echo "LOOK AT: $ANDROID"
fi
[ "$BUILD_FAIL" = 1 ] && exit 4
exit 0
