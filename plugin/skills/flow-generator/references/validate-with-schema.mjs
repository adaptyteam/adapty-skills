#!/usr/bin/env node
/**
 * Schema-validate a flow config against the published JSON Schema.
 *
 *   npm i --prefix ~/.cache/adapty-flow-schema ajv@8        # ONCE, not per call
 *   (cd ~/.cache/adapty-flow-schema && node <this-file> --config flow.working.json
 *
 * `adapty flows config validate` checks publishability, not shape: it passes `fill: "banana"`
 * and `schemaVersion: 999` without complaint. This fills that gap — it reports the wrong-shaped
 * props the server-side validator currently ignores, with a JSON path for each.
 *
 * The schema is the one the Flow Builder generates from its own types, fetched from SCHEMA_URL
 * and cached at $TMPDIR/adapty-flow-schema.latest.json for a day — the same file the skill tells you to
 * grep. Pass --schema <path-or-url> to point elsewhere, or --refresh to re-download. A cached copy
 * that calls a property unknown is fetched again once before that is reported: a copy cached before
 * a builder release does not know the props the release added. ADAPTY_FLOW_SCHEMA_URL replaces
 * SCHEMA_URL (a mirror).
 *
 * Exits 0 when the config matches the schema, 1 when it does not, 2 on bad usage.
 *
 * NOTE the schema describes the newest schemaVersion only. On an older flow, expect real
 * mismatches that are version drift rather than mistakes (a v9 `fill` is one object, the schema
 * wants an array) — pass --baseline so only what your edit introduced is reported.
 */

import {readFileSync, statSync, writeFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import {homedir, tmpdir} from 'node:os'
import {delimiter, join, resolve} from 'node:path'
import {parseArgs} from 'node:util'

const SCHEMA_URL = process.env.ADAPTY_FLOW_SCHEMA_URL || 'https://app.adapty.io/flow-schema/latest.json'
// Named after the schema it holds, so a copy cached from a different schema URL is never read
// as this one.
const CACHE_PATH = join(tmpdir(), 'adapty-flow-schema.latest.json')
const CACHE_MAX_AGE_MS = 24 * 60 * 60 * 1000
const MAX_REPORTED = 40

const USAGE =
  'Usage: node validate-with-schema.mjs --config <flow.json> [--baseline <flow.backup.json>]\n' +
  '         [--schema <path|url>] [--refresh]'

function fail(message) {
  console.error(`${message}\n${USAGE}`)
  process.exit(2)
}

/** ajv is a run-time dependency of the caller: its cache dir, npx, or the current project. */
function loadAjv() {
  const roots = [
    process.cwd(),
    join(homedir(), '.cache', 'adapty-flow-schema'),
    ...(process.env.PATH ?? '')
      .split(delimiter)
      .filter((dir) => dir.endsWith(join('node_modules', '.bin')))
      .map((dir) => join(dir, '..')),
  ]

  for (const root of roots) {
    try {
      return createRequire(join(root, 'noop.js'))('ajv/dist/2020.js')
    } catch {
      continue
    }
  }

  console.error(
    'Could not resolve ajv. Install it ONCE (`npm i --prefix ~/.cache/adapty-flow-schema ajv@8`) '
    + '(any cwd works after that). The `npx --package=ajv@8` form works but costs ~12s PER CALL.',
  )
  process.exit(1)
}

/** The schema and whether it came from the day cache: {schema, cached}. */
async function loadSchema(source, refresh) {
  if (source && !/^https?:\/\//.test(source)) {
    return {cached: false, schema: JSON.parse(readFileSync(resolve(source), 'utf8'))}
  }

  const url = source ?? SCHEMA_URL
  // Only the default URL is cached — an explicit --schema must always be fetched, or it would
  // silently serve whatever the default left behind.
  const cacheable = source === undefined
  const fresh =
    cacheable &&
    !refresh &&
    (() => {
      try {
        // A folder by that name is not a cache: fetch, and skip the write that would fail on it.
        const st = statSync(CACHE_PATH)
        return st.isFile() && Date.now() - st.mtimeMs < CACHE_MAX_AGE_MS
      } catch {
        return false
      }
    })()

  if (fresh) return {cached: true, schema: JSON.parse(readFileSync(CACHE_PATH, 'utf8'))}

  let response
  try {
    response = await fetch(url)
  } catch (error) {
    // The schema is not bundled, so this is the first thing to break without a network.
    fail(
      `Could not reach ${url}: ${error.cause?.message ?? error.message}\n` +
        'Offline? Pass --schema <path> to a local copy of the schema instead.',
    )
  }

  if (!response.ok) fail(`Could not fetch ${url}: HTTP ${response.status}`)
  const text = await response.text()
  // A version that is not published (`/flow-schema/v13.json` before v13 ships) answers 200 with the
  // dashboard's HTML page, so a status check alone passes it and JSON.parse then throws.
  let parsed
  try {
    parsed = JSON.parse(text)
  } catch {
    fail(`${url} did not return a JSON schema (${response.headers.get('content-type') ?? 'no content type'}). `
      + 'That version is probably not published yet.')
  }
  try {
    if (cacheable) writeFileSync(CACHE_PATH, text)
  } catch {
    // a read-only temp dir is not worth failing over
  }

  return {cached: false, schema: parsed}
}

/**
 * Two adjustments to the published schema before compiling, both about what the CLI hands you:
 *
 * 1. `status` is required at the root, but `flows config get` returns it in the ENVELOPE, beside
 *    `config`, never inside it. Left required, every config the CLI produces fails at `/`.
 *
 * 2. Every element, action, fill layer and colour is a `oneOf` over branches told apart only by a
 *    `type` const, so one bad prop on one element comes back as a failure of all ~30 branches
 *    ("must be text", "must be old-price", ...) with the real error buried among them. Rewriting
 *    each such union as if/then on `type` reports only the branch the node actually claims to be.
 */
function prepare(schema) {
  const out = structuredClone(schema)
  if (Array.isArray(out.required)) out.required = out.required.filter((key) => key !== 'status')

  const defs = out.$defs ?? {}
  const resolve = (node) =>
    node?.$ref?.startsWith('#/$defs/') ? defs[node.$ref.slice('#/$defs/'.length)] : node
  // Only a branch that REQUIRES `type` can be selected by it — the hierarchy node's `local`
  // branch carries a `type` const but leaves it optional, and rewriting that union would demand a
  // key real configs never write.
  const typeConst = (branch) => {
    const target = resolve(branch)
    return target?.required?.includes('type') ? target.properties?.type?.const : undefined
  }

  const visit = (node) => {
    if (Array.isArray(node)) return node.forEach(visit)
    if (!node || typeof node !== 'object') return
    for (const key of ['oneOf', 'anyOf']) {
      const branches = node[key]
      if (!Array.isArray(branches) || branches.length < 2) continue
      const consts = branches.map(typeConst)
      if (consts.some((c) => typeof c !== 'string') || new Set(consts).size !== consts.length) continue
      delete node[key]
      node.allOf = [
        ...(node.allOf ?? []),
        {properties: {type: {enum: consts}}, required: ['type']},
        ...branches.map((branch, i) => ({if: {properties: {type: {const: consts[i]}}}, then: branch})),
      ]
    }
    Object.values(node).forEach(visit)
  }
  visit(out)
  return out
}

/**
 * `config update` and `config get` echo an empty top-level `locales: []` and a `defaultLocale`
 * beside the `localization` catalog. The schema calls both unknown, so every config that has been
 * through the server would fail at `/` for a field the server wrote itself. Drop the echo only:
 * a top-level `locales` with entries, or a `defaultLocale` that disagrees with the catalog, is
 * something an author wrote, and stays visible.
 */
function dropServerEcho(cfg) {
  if (!cfg || typeof cfg !== 'object' || !cfg.localization) return cfg
  const out = {...cfg}
  if (Array.isArray(out.locales) && out.locales.length === 0) delete out.locales
  if ('defaultLocale' in out && (!out.defaultLocale || out.defaultLocale === out.localization.defaultLocale)) {
    delete out.defaultLocale
  }
  return out
}

/**
 * ajv reports every branch of every failed union, so one bad prop can produce dozens of errors.
 * Keep the most specific error per location and drop the union wrappers that merely say
 * "nothing matched" — those repeat what the child errors already state, with less detail.
 */
function summarize(errors) {
  const byPath = new Map()

  for (const error of errors) {
    if (error.keyword === 'oneOf' || error.keyword === 'anyOf' || error.keyword === 'if') continue
    const path = error.instancePath || '/'
    let detail
    if (error.keyword === 'additionalProperties') {
      detail = `unknown property "${error.params.additionalProperty}"`
    } else if (error.keyword === 'required') {
      detail = `missing required property "${error.params.missingProperty}"`
    } else if (error.keyword === 'const') {
      // "must be equal to constant" on its own says nothing — name the expected value.
      detail = `must be "${error.params.allowedValue}"`
    } else if (error.params?.allowedValues) {
      detail = `${error.message} (${error.params.allowedValues.join(', ')})`
    } else {
      detail = error.message
    }
    if (!byPath.has(path)) byPath.set(path, new Set())
    byPath.get(path).add(detail)
  }

  return [...byPath].map(([path, details]) => ({details: [...details], path}))
}

let args
try {
  ;({values: args} = parseArgs({
    options: {
      baseline: {type: 'string'},
      config: {type: 'string'},
      refresh: {type: 'boolean'},
      schema: {type: 'string'},
    },
  }))
} catch (error) {
  fail(error.message)
}

if (!args.config) fail('No config: pass --config <path to the flow JSON>.')

let doc
try {
  doc = JSON.parse(readFileSync(resolve(args.config), 'utf8'))
} catch (error) {
  fail(`Could not read ${args.config}: ${error.message}`)
}

// Accept the envelope `flows config get` returns, or a bare config.
const config = dropServerEcho(doc && typeof doc === 'object' && 'config' in doc ? doc.config : doc)

const loaded = await loadSchema(args.schema, args.refresh)
const Ajv = loadAjv()
const compile = (schema) => new (Ajv.default ?? Ajv)({allErrors: true, strict: false}).compile(prepare(schema))
let validate = compile(loaded.schema)

// Compare against the baseline by screen ID, not screen position: inserting or reordering a screen
// shifts every index after it, and a positional key would report the moved screen's old findings
// as new ones. A screen whose ID the other side lacks, at a position whose screen on the other side
// is gone too, is the same screen renamed: it keys by the baseline's ID.
const ids = (doc) => new Set((doc?.screens ?? []).map((s) => s?.id))
const byScreenId = (doc, other) => (path) =>
  path.replace(/^\/screens\/(\d+)(?=\/|$)/, (whole, i) => {
    const id = doc?.screens?.[Number(i)]?.id
    if (typeof id !== 'string') return whole
    if (!other || ids(other).has(id)) return `/screens/${id}`
    const was = other?.screens?.[Number(i)]?.id
    return typeof was === 'string' && !ids(doc).has(was) ? `/screens/${was}` : `/screens/${id}`
  })
const key = (stable) => ({details, path}) => details.map((d) => `${stable(path)} :: ${d}`)
let found = validate(config) ? [] : summarize(validate.errors)
if (loaded.cached && found.some(({details}) => details.some((d) => d.startsWith('unknown property')))) {
  // A copy cached before a builder release does not know the props the release added.
  validate = compile((await loadSchema(undefined, true)).schema)
  found = validate(config) ? [] : summarize(validate.errors)
  console.error('The cached schema did not know a property, so the published schema was fetched again.')
}

// A flow older than the schema fails in hundreds of places that have nothing to do with the edit
// being made. Validating the backup too, and reporting only what is new, cuts that to signal.
let preexisting = new Set()
let baseline = null
if (args.baseline) {
  let baseDoc
  try {
    baseDoc = JSON.parse(readFileSync(resolve(args.baseline), 'utf8'))
  } catch (error) {
    fail(`Could not read ${args.baseline}: ${error.message}`)
  }

  const base = dropServerEcho(baseDoc && typeof baseDoc === 'object' && 'config' in baseDoc ? baseDoc.config : baseDoc)
  baseline = base
  if (!validate(base)) preexisting = new Set(summarize(validate.errors).flatMap(key(byScreenId(base))))
}

const fresh = found
  .map(({details, path}) => ({details: details.filter((d) => !preexisting.has(`${byScreenId(config, baseline)(path)} :: ${d}`)), path}))
  .filter(({details}) => details.length > 0)

const scope = args.baseline ? ' new since the baseline' : ''

if (fresh.length === 0) {
  const note = args.baseline && found.length ? ` ${preexisting.size} pre-existing issue(s) ignored.` : ''
  const what = args.baseline ? 'no new problems since the baseline' : 'no problems'
  console.log(`Schema OK — ${what} in ${args.config} (schemaVersion ${config.schemaVersion}).${note}`)
  process.exit(0)
}

console.error(`Schema FAILED — ${fresh.length} location(s)${scope} in ${args.config} (schemaVersion ${config.schemaVersion}):\n`)
for (const {details, path} of fresh.slice(0, MAX_REPORTED)) {
  console.error(`  ${path || '/'}`)
  for (const detail of details) console.error(`      ${detail}`)
}
if (fresh.length > MAX_REPORTED) console.error(`\n  … and ${fresh.length - MAX_REPORTED} more locations.`)
if (!args.baseline) {
  console.error(
    '\nIf this flow predates the schema, most of these are version drift, not mistakes. ' +
      'Re-run with --baseline flow.backup.json to see only what your edit introduced.',
  )
}

process.exit(1)
