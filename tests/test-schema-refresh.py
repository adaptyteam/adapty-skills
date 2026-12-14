#!/usr/bin/env python3
"""A schema cached before a builder release must not refuse the props that the release added.

Repo-only. Runs the shipped `validate-with-schema.mjs` from the ajv cache dir, the way `gates.sh`
does, and skips if ajv is not installed there. The published schema is served from a local
server (`ADAPTY_FLOW_SCHEMA_URL`), and the day cache lives in a temporary `TMPDIR`, so the test
reaches no network and leaves no cache behind.

    SILENT  -- a cached schema that does not know `fillRules`, a published one that does: the
               cache is fetched again once and the config passes
    FIRES   -- the published schema does not know it either: `unknown property "fillRules"`
    SILENT  -- a config that the cached schema accepts: no fetch at all

Usage: python3 tests/test-schema-refresh.py    # 0 all pass, 1 a case regressed
"""
import http.server, json, os, subprocess, sys, tempfile, threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VALIDATOR = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references',
                         'validate-with-schema.mjs')
AJV_DIR = os.path.expanduser(os.environ.get('AJV_DIR', '~/.cache/adapty-flow-schema'))

if not os.path.isdir(os.path.join(AJV_DIR, 'node_modules', 'ajv')):
    print(f'SKIP  no ajv in {AJV_DIR}')
    sys.exit(0)

FILL = {'type': 'array', 'items': {'type': 'object'}}
TRANSITION = {'type': 'object', 'additionalProperties': False,
              'required': ['type', 'duration', 'easing'],
              'properties': {'type': {'enum': ['none', 'fade']},
                             'duration': {'type': 'integer', 'minimum': 0, 'maximum': 60000},
                             'easing': {'enum': ['linear', 'ease-in', 'ease-out', 'ease-in-out']}}}


def schema(with_rules):
    props = {'fill': FILL}
    if with_rules:
        props['fillRules'] = {'type': 'array', 'items': {
            'type': 'object', 'required': ['when', 'fill'], 'additionalProperties': False,
            'properties': {'when': {}, 'fill': FILL}}}
        props['fillTransition'] = TRANSITION
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object',
            'required': ['schemaVersion', 'screens'],
            'properties': {'schemaVersion': {'type': 'integer'}, 'screens': {'type': 'array', 'items': {
                'type': 'object', 'required': ['id', 'props'],
                'properties': {'id': {'type': 'string'},
                               'props': {'type': 'object', 'additionalProperties': False,
                                         'properties': props}}}}}}


SOLID = [{'type': 'color', 'color': {'type': 'hex', 'hex': '#FFFFFF'}}]
RULE = {'when': {'type': '&&', 'predicates': [
    {'type': '==', 'left': {'type': 'var', 'variableId': 'period.selectedOptionId'},
     'right': {'type': 'const', 'value': 'el_yearly'}}]},
        'fill': [{'type': 'color', 'color': {'type': 'hex', 'hex': '#1E1E1E'}}]}
WITH_RULES = {'schemaVersion': 13, 'screens': [{'id': 'scr_a', 'props': {
    'fill': SOLID, 'fillRules': [RULE],
    'fillTransition': {'type': 'fade', 'duration': 300, 'easing': 'ease-out'}}}]}
STATIC = {'schemaVersion': 13, 'screens': [{'id': 'scr_a', 'props': {'fill': SOLID}}]}

fails = []


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {detail[:600]}')


def run(config, cached, published):
    """(exit code, output, number of fetches) of one validator run with a fresh day cache."""
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            body = json.dumps(published).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            json.dump(cached, open(os.path.join(tmp, 'adapty-flow-schema.latest.json'), 'w'))
            cp = os.path.join(tmp, 'c.json')
            json.dump(config, open(cp, 'w'))
            env = dict(os.environ, TMPDIR=tmp, NO_PROXY='127.0.0.1', no_proxy='127.0.0.1',
                       ADAPTY_FLOW_SCHEMA_URL=f'http://127.0.0.1:{server.server_port}/latest.json')
            r = subprocess.run(['node', VALIDATOR, '--config', cp], cwd=AJV_DIR, env=env,
                               capture_output=True, text=True, timeout=120)
            return r.returncode, r.stdout + r.stderr, len(hits)
    finally:
        server.shutdown()


code, out, hits = run(WITH_RULES, schema(False), schema(True))
check('a cache from before the release is fetched again and the new props pass',
      code == 0 and hits == 1 and 'fetched again' in out, out)

code, out, hits = run(WITH_RULES, schema(False), schema(False))
check('a published schema that does not know the props still refuses them',
      code == 1 and hits == 1 and 'unknown property "fillRules"' in out, out)

code, out, hits = run(STATIC, schema(False), schema(True))
check('a config that the cache accepts makes no fetch', code == 0 and hits == 0, out)

if fails:
    print('\n'.join(['', 'FAILED:'] + fails))
    sys.exit(1)
print('all cases pass')
