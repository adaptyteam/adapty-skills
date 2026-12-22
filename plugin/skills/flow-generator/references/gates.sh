#!/bin/bash
# All of phase 3 in ONE tool call. Runs every gate over the SAME bytes and prints one verdict.
#
#   gates.sh draft.json                          # local gates only
#   gates.sh draft.json <APP_UUID> <FLOW_ID>     # + the ids read and the publish gate
#   BASELINE=flow.backup.json KEEP=kept.txt gates.sh ...   # the fetched flow; the values the user kept
#
# Why this exists: the gates were three separate commands, i.e. three agent turns at ~30 s of
# round-trip each — far more than the checks themselves cost. Order is deliberate: the local
# structural walk first (it names every defect at once), then the ids read, then `validate` (one
# stage's problems per round trip, plus the schema findings, and the only one that needs it).
#
# Exit 0 only if nothing blocking was found. `validate` needs an existing flow id purely as a
# target; the call is read-only and saves nothing.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="${1:?usage: gates.sh <config.json> [APP_UUID FLOW_ID]}"
APP="${2:-}"; FLOW="${3:-}"
[ -f "$CFG" ] || { echo "gates: no such file: $CFG" >&2; exit 2; }
# The CLI refuses any id that is not a whole UUID ("Invalid flow ID format."), a short one included.
UUID_RE='^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
for pair in "APP_UUID:$APP:apps list --json" "FLOW_ID:$FLOW:flows list --app <APP_UUID> --json"; do
  name="${pair%%:*}"; rest="${pair#*:}"; val="${rest%%:*}"; where="${rest#*:}"
  if [ -n "$val" ] && ! [[ "$val" =~ $UUID_RE ]]; then
    echo "gates: $name '$val' is not a whole UUID; the CLI takes only the full id, as \`$where\` prints it" >&2
    exit 2
  fi
done
# Python 3 by RUNNING each candidate, never by name: on Windows `python3` is usually the Microsoft
# Store stub, which is on PATH, prints an install hint and fails — so the structural step failed
# while the gate itself looked broken. `-X utf8` because Windows otherwise reads and prints the
# config in the console code page, and a non-Latin locale does not survive that. PYTHON= wins.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3 python "py -3"; do
    if $c -X utf8 -c 'import sys; sys.exit(sys.version_info[0] != 3)' >/dev/null 2>&1; then PY="$c -X utf8"; break; fi
  done
fi
[ -n "$PY" ] || { echo "gates: no Python 3 found (tried python3, python, py -3) — set PYTHON=/path" >&2; exit 2; }
# Absolute paths, so every step reads the same file whatever directory it runs from.
CFG="$(cd "$(dirname "$CFG")" && pwd)/$(basename "$CFG")"
[ -n "${BASELINE:-}" ] && [ -f "$BASELINE" ] && \
  BASELINE="$(cd "$(dirname "$BASELINE")" && pwd)/$(basename "$BASELINE")"
# A whole `flows draft get` document holds every layout and no config of its own: the structural
# walk would read it as a legacy document and send the user to re-save a sound flow.
for f in "$CFG" "${BASELINE:-}"; do
  [ -n "$f" ] && [ -f "$f" ] || continue
  if $PY -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if isinstance(d,dict) and "shared_config" in d and "layouts" in d else 1)' "$f" 2>/dev/null; then
    echo "gates: $f is a whole flow draft (flows draft get), not one config. Cut each layout you changed with" >&2
    echo "       python3 references/layout-config.py <draft> <layout>, and run gates.sh over each file it prints." >&2
    exit 2
  fi
done
# The publish gate takes the BARE config and answers an envelope with "Invalid flow input", which
# reads exactly like a broken document. `config get`/`config update` return the envelope, so unwrap
# one here instead of letting the gate fail on the file's shape.
if $PY -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if isinstance(d,dict) and isinstance(d.get("config"),dict) else 1)' "$CFG" 2>/dev/null; then
  BARE="$(mktemp "${TMPDIR:-/tmp}/gates-bare.XXXXXX")"
  $PY -c 'import json,sys; json.dump(json.load(open(sys.argv[1]))["config"], open(sys.argv[2],"w"))' "$CFG" "$BARE"
  echo "gates: $CFG is an envelope; checking its .config"
  CFG="$BARE"
fi

# The CLI is the one SKILL.md phase 1 resolved: pass it as ADAPTY, or have `adapty` on PATH. This
# script never launches a package itself, so what runs is always the CLI the run already chose.
ADAPTY_BIN=${ADAPTY:-}
if [ -z "$ADAPTY_BIN" ] && command -v adapty >/dev/null 2>&1; then ADAPTY_BIN="adapty"; fi
if [ -z "$ADAPTY_BIN" ] && [ -n "$APP" ]; then
  echo "gates: no Adapty CLI. Install it (npm install -g adapty) or pass the command: ADAPTY='npx --yes adapty@latest' gates.sh ..." >&2
  exit 2
fi

fail=0
# The digest through Python, which this script already requires: `md5` is not on PATH in every
# shell (a sandboxed one on a Mac lacks it) and macOS has no `md5sum`, so the old fallback chain
# printed "command not found" and an empty digest.
md5="$($PY -c 'import hashlib, sys; print(hashlib.md5(open(sys.argv[1], "rb").read()).hexdigest())' "$CFG")"
echo "== gates over $CFG  (md5 ${md5:0:12})"

# A flow with more layouts than `config get` shows: `config update` writes the default layout only.
if [ -n "${BASELINE:-}" ] && [ -f "$BASELINE" ]; then
  $PY -c 'import json,sys
d=json.load(open(sys.argv[1])); n=d.get("layouts_count") if isinstance(d,dict) else None
if isinstance(n,int) and n>1:
    print(f"!! LAYOUTS: this flow has {n} layouts and this file is the default one. An edit to an element or a screen")
    print("   reaches only that layout through config update: read references/layouts.md before the write.")' "$BASELINE" 2>/dev/null
fi
echo "-- 1/3 structure (verify-config.py)"
# BASELINE does double duty: verify-config.py uses it to tell a price THIS draft invented from one
# the flow already had, and the publish gate to tell this edit's errors and schema findings from
# the flow's own.
if [ -n "${BASELINE:-}" ] && [ -f "$BASELINE" ]; then
  if $PY "$HERE/verify-config.py" --baseline "$BASELINE" "$CFG"; then :; else fail=1; fi
else
  if $PY "$HERE/verify-config.py" "$CFG"; then :; else fail=1; fi
fi

# `validate` answers `valid: true` for a product id the app does not have, a store code in place
# of an Adapty id, and an offer that is not one of its product's offers; the builder then
# refuses the publish. So the ids are read against the app here: one
# `products list`, and one `product-offers list` per product bound with an offer. A flow that binds
# nothing makes no call.
echo "-- 2/3 bound products and offers exist in the app"
if [ -z "$APP" ]; then
  echo "   SKIPPED — pass APP_UUID to read them"
else
  if $PY - "$CFG" "$APP" "$ADAPTY_BIN" <<'PYEOF'
import json, os, re, shlex, shutil, subprocess, sys
cfg, app = json.load(open(sys.argv[1], encoding='utf-8')), sys.argv[2]
# Windows: a POSIX split drops the backslashes of C:\...\adapty.cmd, and `adapty` and `npx` are .cmd shims
cli = [a.strip('"') for a in shlex.split(sys.argv[3], posix=os.name != 'nt')]
cli[0] = shutil.which(cli[0]) or cli[0]
pairs, where = set(), {}
def bind(pid, oid, at):
    if isinstance(pid, str) and pid:
        oid = oid if isinstance(oid, str) and oid else None
        pairs.add((pid, oid)); where.setdefault((pid, oid), at)
def walk(o, at):
    if isinstance(o, dict):
        if o.get('type') == 'product' and isinstance((o.get('props') or {}).get('product'), dict):
            p = o['props']['product']; bind(p.get('id'), p.get('offerId'), at)
        bought = (o.get('payload') or {}).get('product') if o.get('type') == 'purchase' else None
        if isinstance(bought, dict) and bought.get('type') == 'const' and isinstance(bought.get('value'), dict):
            bind(bought['value'].get('id'), bought['value'].get('offerId'), at)
        if o.get('kind') == 'product':
            bind(o.get('id'), o.get('offerId'), at)
        if isinstance(o.get('fallbackOfferId'), str):
            bind(o.get('id'), o['fallbackOfferId'], at)
        v = o.get('variableId')
        if isinstance(v, str) and re.match(r'[0-9a-fA-F-]{36}(@\w+)?\.', v):
            bind(v[:36], None, at)
        for v in o.values(): walk(v, at)
    elif isinstance(o, list):
        for v in o: walk(v, at)
for s in cfg.get('screens') or []:
    walk(s, s.get('id'))
    for p in s.get('products') or []: bind(p.get('id'), p.get('offerId'), s.get('id'))
for sid, m in ((cfg.get('_meta') or {}).get('screens') or {}).items():
    for p in m.get('products') or []: bind(p.get('id'), p.get('offerId'), sid)
walk(cfg.get('components') or {}, 'a component')
if not pairs:
    print('   no products bound'); sys.exit(0)
def read(args):
    try: r = subprocess.run(cli + args + ['--app', app, '--json'], capture_output=True, text=True)
    except OSError as e: raise RuntimeError(f'cannot start {cli[0]}: {e}; pass the full path of the CLI as ADAPTY')
    try: d = json.loads(r.stdout)
    except Exception: d = None
    if not isinstance(d, dict) or 'data' not in d:
        raise RuntimeError((r.stdout or r.stderr).strip()[:200])
    return d
try:
    prods, page = {}, 1
    while True:
        d = read(['products', 'list', '--page-size', '100', '--page', str(page)])
        prods.update({p['id']: p for p in d['data']})
        if page >= ((d.get('meta') or {}).get('pagination') or {}).get('pages', 1): break
        page += 1
except RuntimeError as e:
    print(f'   COULD NOT READ products list ({e}) — check each id with `products get` before publishing')
    sys.exit(1)
bad = 0
for pid in sorted({p for p, _ in pairs}):
    if pid not in prods:
        bad += 1
        at = next(a for (p, _), a in sorted(where.items(), key=str) if p == pid)
        print(f'   NOT IN THIS APP: product {pid} (on {at}). validate passes it; rebind it to a'
              f' product from `products list`')
# A product with no store product id passes `validate` and publishes, and on a device its price
# never loads. Advisory: a product is often created first and pushed to the store later.
for pid in sorted({p for p, _ in pairs if p in prods}):
    vend = prods[pid].get('vendor_products')
    if isinstance(vend, dict) and not any(isinstance(s, dict) and s.get('product_id')
                                          for s in vend.values()):
        print(f'   NO STORE ID (advisory): {prods[pid].get("title", pid)} has no App Store or'
              f' Google Play product id, so a device shows no price for it and cannot sell it.'
              f' Push it with `products push` or set its store id before users see this flow')
for pid in sorted({p for p, o in pairs if o and p in prods}):
    try:
        offers = {o['id']: o for o in read(['product-offers', 'list', '--product', pid])['data']}
    except RuntimeError as e:
        print(f'   COULD NOT READ the offers of {prods[pid].get("title", pid)} ({e})'); bad += 1; continue
    for oid in sorted(o for p, o in pairs if p == pid and o and o not in offers):
        bad += 1
        have = '; '.join(f'{o.get("title")} = {i}' for i, o in offers.items()) or 'none'
        print(f'   NOT AN OFFER OF {prods[pid].get("title", pid)}: {oid}. Bind an `id` from'
              f' `product-offers list` (its offers: {have})')
if not bad:
    print(f'   ok — {len({p for p, _ in pairs})} product(s), {len({o for _, o in pairs if o})} offer(s), all in this app')
sys.exit(1 if bad else 0)
PYEOF
  then :; else fail=1; fi
fi

echo "-- 3/3 publish gate and schema (flows config validate)"
if [ -z "$APP" ] || [ -z "$FLOW" ]; then
  echo "   SKIPPED — pass APP_UUID and FLOW_ID to run it. A green local pass is NOT a publish gate."
  fail=1
else
  # ONE `validate` at a time across every gates.sh run on this machine. Gates over several flows
  # at once made validate answer http_502 for most of them; validate.md says to run it alone, but
  # agents run this script, so the script enforces it. `mkdir` is the lock because it is atomic
  # everywhere and macOS has no `flock`. The holder writes its pid; a lock whose holder is gone,
  # or that never got a pid, is taken over, and after ten minutes this run goes ahead anyway.
  LOCK="${TMPDIR:-/tmp}/adapty-gates-validate.lock"
  unlock_validate() { [ "$(cat "$LOCK/pid" 2>/dev/null)" = "$$" ] && rm -rf "$LOCK"; return 0; }
  held=1; waited=0; misses=0
  while ! mkdir "$LOCK" 2>/dev/null; do
    if [ ! -d "$LOCK" ]; then                     # released just now, or no lock can be made here
      misses=$((misses + 1)); [ "$misses" -lt 5 ] && continue
      held=0; break                               # run unserialized rather than not at all
    fi
    holder="$(cat "$LOCK/pid" 2>/dev/null || true)"
    if { [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; } \
        || { [ -z "$holder" ] && [ "$waited" -ge 10 ]; }; then
      rm -rf "$LOCK"; continue
    fi
    if [ "$waited" -ge 600 ]; then
      echo "   still locked by pid $holder after 10 minutes — validating anyway"; held=0; break
    fi
    [ "$waited" -eq 0 ] && echo "   waiting: another gates.sh run is validating (pid ${holder:-?}); validate runs one at a time, because parallel calls answer http_502"
    sleep 1; waited=$((waited + 1))
  done
  if [ "$held" -eq 1 ]; then
    echo "$$" > "$LOCK/pid"
    trap unlock_validate EXIT
    trap 'unlock_validate; exit 130' INT TERM
    [ "$waited" -gt 0 ] && echo "   validating now (waited ${waited}s)"
  fi

  # stdout is the JSON and nothing else; stderr goes to its own file. The CLI writes warnings
  # there (`Warning: Using non-default API URL`), and merged into stdout they made every verdict
  # unparseable.
  VERR="$(mktemp "${TMPDIR:-/tmp}/adapty-validate-err.XXXXXX")"
  run_validate() {  # $1 = config file -> the CLI's JSON answer, one 502 retried
    local raw
    raw="$($ADAPTY_BIN flows config validate --app "$APP" "$FLOW" --config-file "$1" --json 2>"$VERR")"
    case "$raw $(cat "$VERR")" in *http_502*|*http_504*)
      echo "   validate answered a gateway error (the server, not your config); retrying once in 5 s" >&2
      sleep 5
      raw="$($ADAPTY_BIN flows config validate --app "$APP" "$FLOW" --config-file "$1" --json 2>"$VERR")" ;;
    esac
    printf '%s\n' "$raw"
  }
  # $1 = config file, $2 = the answer file -> the verdict on line 1, then the schema and warning
  # lines. A refusal's `issues` mix warnings in with the errors, often dozens ahead of the one that
  # refused the flow, so the verdict lists the errors alone. The schema findings (`schema_*`) are
  # warnings too, never a refusal, and they get their own line.
  verdict_of() {
    run_validate "$1" > "$2"
    $PY - "$2" "$VERR" 2>/dev/null <<'PYEOF'
import json, sys
raw = open(sys.argv[1], encoding="utf-8").read()
try:
    d = json.loads(raw)
except Exception:
    err = " ".join(open(sys.argv[2], encoding="utf-8", errors="replace").read().split())
    print("UNPARSEABLE — the CLI printed no JSON: " + (raw.strip() or err)[:200]); raise SystemExit
def line(i): return str(i.get("message")) + (" @ " + str(i["path"]) if i.get("path") else "")
entries = (d.get("issues") or []) + (d.get("warnings") or [])
errs = [i for i in entries if i.get("severity") != "warning"]
schema = [i for i in entries if str(i.get("code") or "").startswith("schema_")]
found = [i for i in schema if i.get("code") not in ("schema_not_checked", "schema_findings_not_listed")]
warns = [i for i in entries if i.get("severity") == "warning" and i not in schema]
v = d.get("valid")
if v is True:
    print("valid: true")
elif v is False:
    print(f"valid: false — {len(errs)} error(s): " + "; ".join(line(i) for i in errs[:5] or [{"message": "(no issues listed)"}])
          + ("; …" if len(errs) > 5 else ""))
else:
    print("API ERROR (not a verdict — retry this run alone, not beside another): " + json.dumps(d)[:160]); raise SystemExit
for i in schema:
    if i.get("code") == "schema_not_checked":
        print("schema: NOT CHECKED — " + str(i.get("message")))
if found:
    print(f"schema: {len(found)} finding(s): " + "; ".join(line(i) for i in found[:5]) + ("; …" if len(found) > 5 else ""))
for i in schema:
    if i.get("code") == "schema_findings_not_listed":
        print("schema: " + str(i.get("message")))
if warns:
    print(f"{len(warns)} warning(s), properties the device drops: " + "; ".join(line(i) for i in warns[:3]) + ("; …" if len(warns) > 3 else ""))
PYEOF
  }
  # $1 = answer file, $2 = errors|schema, $3 = the config it answers -> one entry per line,
  # "message @ path", sorted. A schema path names a screen by its index, so it is rewritten to the
  # screen's id: a screen inserted ahead of another would otherwise make that one's old findings
  # read as new.
  entries_of() {
    $PY - "$1" "$2" "$3" 2>/dev/null <<'PYEOF' | sort -u
import json, re, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    raise SystemExit
try:
    c = json.load(open(sys.argv[3], encoding="utf-8"))
    c = c.get("config", c) if isinstance(c, dict) and isinstance(c.get("config"), dict) else c
    ids = [str(s.get("id")) for s in c.get("screens") or []]
except Exception:
    ids = []
def by_id(m):
    n = int(m.group(1))
    return "/screens[" + ids[n] + "]" if n < len(ids) else m.group(0)
for i in (d.get("issues") or []) + (d.get("warnings") or []):
    code = str(i.get("code") or "")
    if sys.argv[2] == "errors" and i.get("severity") != "warning" \
            or sys.argv[2] == "schema" and code.startswith("schema_") \
            and code not in ("schema_not_checked", "schema_findings_not_listed"):
        print(str(i.get("message")) + " @ " + re.sub(r"^/screens/(\d+)", by_id, str(i.get("path"))))
PYEOF
  }
  ANS="$(mktemp "${TMPDIR:-/tmp}/adapty-validate.XXXXXX")"
  out="$(verdict_of "$CFG" "$ANS")"
  verdict="$(printf '%s\n' "$out" | head -1)"
  printf '%s\n' "$out" | sed 's/^/   /'
  case "$verdict" in "valid: true") ;; *) fail=1 ;; esac
  # An error or a schema finding the fetched config already had is not this run's, and an error's
  # stage can hide this run's errors behind it. The flow's own schema findings do not block; this
  # edit's do. Without these lines the agent cannot tell the two apart; SKILL.md says what to do.
  case "$verdict" in "valid: "*)
    bare="$(mktemp "${TMPDIR:-/tmp}/adapty-baseline.XXXXXX")"
    # The backup is the `config get` envelope; validate takes the bare config inside it.
    [ -n "${BASELINE:-}" ] && [ -f "$BASELINE" ] && [ -n "$(entries_of "$ANS" errors "$CFG")$(entries_of "$ANS" schema "$CFG")" ] && $PY -c '
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
json.dump(d.get("config", d) if isinstance(d, dict) else d, open(sys.argv[2], "w", encoding="utf-8"))
' "$BASELINE" "$bare" 2>/dev/null
    BANS="$(mktemp "${TMPDIR:-/tmp}/adapty-validate-base.XXXXXX")"
    [ -s "$bare" ] && verdict_of "$bare" "$BANS" >/dev/null
    for kind in errors schema; do
      mine="$(comm -23 <(entries_of "$ANS" $kind "$CFG") <(entries_of "$BANS" $kind "$bare"))"
      old="$(comm -12 <(entries_of "$ANS" $kind "$CFG") <(entries_of "$BANS" $kind "$bare") | grep -c . || true)"
      label="$([ $kind = errors ] && echo "errors" || echo "schema findings")"
      # KEEP: a file of the lines below that the user chose to keep, one per line, copied as
      # printed. Those are decided: they no longer stop the gate, are not listed as yours, and
      # nobody asks again.
      if [ $kind = schema ] && [ -n "$mine" ] && [ -n "${KEEP:-}" ] && [ -f "$KEEP" ]; then
        kept="$(printf '%s\n' "$mine" | grep -cxF -f "$KEEP" || true)"
        mine="$(printf '%s\n' "$mine" | grep -vxF -f "$KEEP" || true)"
        [ "${kept:-0}" -gt 0 ] && echo "   KEPT on the user's word ($(basename "$KEEP")): $kept schema finding(s). Decided: do not raise them again."
      fi
      if [ "${old:-0}" -gt 0 ] && [ -z "$mine" ]; then
        echo "   ALREADY IN $(basename "$BASELINE"): the fetched config has these same $label, before this run's edit."
        [ $kind = errors ] && echo "   They are not yours, and their stage can hide anything of yours behind it."
      elif [ "${old:-0}" -gt 0 ]; then
        echo "   ALREADY IN $(basename "$BASELINE"): $old of these $label were in the fetched config. Yours:"
        printf '%s\n' "$mine" | head -5 | sed 's/^/     /'
      fi
      if [ $kind = schema ] && [ -n "$mine" ]; then
        fail=1
        if [ "${old:-0}" -eq 0 ]; then
          echo "   the schema findings are this edit's: fix each value you chose before the write. Yours:"
          printf '%s\n' "$mine" | head -10 | sed 's/^/     /'
        fi
      fi
    done
    rm -f "$bare" "$BANS" ;;
  esac
  rm -f "$ANS"
  rm -f "$VERR"
fi

echo
if [ "$fail" -eq 0 ]; then echo "== ALL GATES PASS over ${md5:0:12}"; else echo "== NOT CLEAR — see above"; fi
exit "$fail"
