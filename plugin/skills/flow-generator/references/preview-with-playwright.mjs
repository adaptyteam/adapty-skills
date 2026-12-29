#!/usr/bin/env node
/**
 * Screenshot flow-config screens through the render page's file input, in one browser launch.
 *
 *   npm i --prefix ~/.cache/adapty-flow-playwright playwright-core      # ONCE; no browser download
 *   (cd ~/.cache/adapty-flow-playwright && node <abs-path>/preview-with-playwright.mjs \
 *     --config /abs/flow.json --screen scr_a --screen scr_b --out /abs/dir/shot-{screen}.png)
 *
 * `shoot.sh` runs this for you when the package is installed (and installs it once when npm is
 * there). Paths must be ABSOLUTE: the command runs from the cache dir.
 *
 * It opens the render page on a short URL and hands the config to the page's file input, so the
 * config never travels through the address bar: no URL length limit, whatever the config's size,
 * locale count or image previews.
 *
 * Browser: $CHROME first (any Chromium-based browser: Chrome, Chromium, Edge, Brave), then the
 * installed Chrome, Edge, Brave, Chromium, Vivaldi or Opera at their usual places, and only then
 * Playwright's own Chromium, which needs `npx playwright install chromium` once.
 *
 * What it does for every screen:
 *   - prints `[i/n] <screen>` to stderr as it starts, and the PNG's path to stdout once written;
 *   - hides anything the page draws over the screen that is not part of it (a toast, a
 *     maintenance banner) and names it;
 *   - when the screen scrolls, also writes `<out>-scroll.png`: every scroll position, left to
 *     right, so content below the fold is seen;
 *   - retries once, with a longer wait, when the page errors, stays blank or never draws. That
 *     happens and is usually gone on the retry; it says when it retried.
 *
 *   --locale <code>     render that language: a copy where it is the default and only language;
 *                       a value it lacks (usually an image) shows the default language's value
 *   --appearance dark   render the dark appearance: a copy where each theme colour with a dark
 *                       version shows it; the page itself always draws light
 *   --no-previews       drop every image `previewValue` (shoot.sh uses it to shorten a URL)
 *   --settled           render each screen as it stands once its On Appear Show and Hide actions
 *                       have run: an element that starts hidden and On Appear shows draws shown.
 *                       The page itself never runs On Appear; the screen still does not move on
 *   --preview-values <p> render with the sample values in this JSON object, laid over the config's
 *                       own `previewValues`; `system.region` and `system.language` replace that
 *                       operand in every condition; the config file itself is never changed
 *   --save-config <p>   write the config as it would be rendered and stop; needs no browser
 *   --time-limit <s>    start no new screen after this many seconds; the rest are listed
 *   --to-png <image>    no flow: redraw one WebP, JPEG or PNG file as a PNG at --out, at --height
 *                       pixels when given (width in proportion). native-check.sh uses it, because
 *                       montage.py reads PNG only and a native render is a 3x WebP
 *   --review-screenshot an App Store review screenshot instead: iPhone 14 portrait at 3x, a
 *                       1170x2532 JPEG (--out defaults to review.jpg), no scroll views. Apple
 *                       takes only exact screen sizes with no alpha channel, and a browser's PNG
 *                       carries one even when every pixel is opaque; any other size fails
 *
 * Exit: 0 every screen rendered; 1 one or more did not; 2 bad usage or config; 3 no browser;
 * 4 nothing drew at all and the page gave no reason (it did not load, or did not take the file).
 *
 * An agent that already has a browser tool can drive the page the same way: open
 * <app-url>/flow-preview?screen=…&device=…&orientation=…, set the config file on
 * [data-testid="preview-config-input"], then screenshot [data-screen-content].
 */

import {existsSync, mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import {homedir} from 'node:os'
import {basename, delimiter, dirname, extname, join, resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {parseArgs} from 'node:util'

const CONFIG_INPUT_SELECTOR = '[data-testid="preview-config-input"]'
const SCREEN_CONTENT_SELECTOR = '[data-screen-content]'
const DEFAULT_APP_URL = 'https://app.adapty.io'
const SETTLE_MS = 500
const TIMEOUT_MS = 30_000
const RETRY_TIMEOUT_MS = 60_000
const IMAGE_WAIT_MS = 10_000
// Messages the page draws INSTEAD of a screen when the request itself is wrong. A retry cannot
// change these, so they fail at once.
// Network errors that mean the host is not reachable from here at all, as opposed to slow.
const UNREACHABLE_ERRORS = /net::ERR_(TUNNEL_CONNECTION_FAILED|PROXY_[A-Z_]+|NAME_NOT_RESOLVED|CONNECTION_REFUSED|ADDRESS_UNREACHABLE|INTERNET_DISCONNECTED|BLOCKED_[A-Z_]+)/
const FINAL_PAGE_MESSAGES = [/Unknown device "/, /No screen "/, /Flow has no screens/, /Config must be a flow/]
// The review size is fixed: iphone-14 is 390x844 points, so 3x is 1170x2532, one of Apple's sizes.
const REVIEW = {device: 'iphone-14', height: 2532, orientation: 'portrait', scale: 3, width: 1170}

const USAGE =
  'Usage: node preview-with-playwright.mjs --config <flow.json> [--screen <id> ...]\n' +
  '         [--out shot.png | --out <dir>/shot-{screen}.png] [--device iphone-14] [--orientation portrait]\n' +
  '         [--locale <code>] [--appearance light|dark] [--settled] [--no-previews] [--preview-values <samples.json>] [--save-config <path>]\n' +
  '         [--time-limit <s>] [--app-url <url>]\n' +
  '         [--review-screenshot]  (iPhone 14 portrait at 3x, JPEG; --out defaults to review.jpg)\n' +
  '   or: node preview-with-playwright.mjs --to-png <image> --out <file.png> [--height <px>]'

class UsageError extends Error {}

// ---------------------------------------------------------------------------------------------
// The config: read, normalise, and the copies (--locale, --appearance, --no-previews,
// --preview-values). No
// browser needed.

/**
 * The render page insists on `{flow, remoteConfigs}`, which is neither of the two shapes you
 * actually have on disk: `flows config get` returns `{config, remote_configs, …}`, and
 * `validate`/`update` take the bare flow. Accept all three so the caller never has to care.
 */
export function normalize(doc) {
  if (doc && typeof doc === 'object' && 'flow' in doc) return doc
  if (doc && typeof doc === 'object' && 'config' in doc) {
    return {flow: doc.config, remoteConfigs: doc.remote_configs ?? doc.remoteConfigs ?? null}
  }

  return {flow: doc, remoteConfigs: null}
}

const isRecord = (v) => typeof v === 'object' && v !== null && !Array.isArray(v)
const emptyText = (n) => isRecord(n) && n.type === 'text' && n.text === ''
const emptyParagraph = (n) =>
  isRecord(n) && n.type === 'paragraph' && (n.content == null || (Array.isArray(n.content) && n.content.every(emptyText)))

/** "Missing" for a catalog value, the same predicate as `localization.py`'s `is_empty`. */
export function isEmpty(kind, value) {
  if (value === undefined || value === null) return true
  if (kind === 'rich-text') {
    if (typeof value === 'string') return value === ''
    return Array.isArray(value) && value.every(emptyParagraph)
  }

  if (kind === 'rich-string') return typeof value === 'string' ? value === '' : Array.isArray(value) && value.length === 0
  if (kind === 'image') return !isRecord(value) || value.url === ''
  if (kind === 'video') return !isRecord(value) || value.videoUrl === ''
  return false
}

/**
 * A copy that renders `code`. The render page draws `localization.defaultLocale`, so the copy makes
 * `code` the default AND the only locale (which also shortens a preview URL by every other
 * language). A value `code` lacks falls back to the original default's, so an image stored only
 * under the first language does not render empty. Returns how many values fell back, per kind.
 */
export function localeCopy(flow, code) {
  const lz = flow?.localization
  if (!isRecord(lz) || !isRecord(lz.content) || !Array.isArray(lz.locales)) {
    const v = flow?.schemaVersion
    if (typeof v === 'number' && v < 12) {
      throw new UsageError(
        `This config is schemaVersion ${v}, too old to convert here, so only its default language ` +
          'renders locally. Show another language on a device with `node references/mobile-preview.mjs ' +
          '--locale <code>`, or have the user open and save the flow in the Flow Builder, then fetch it again.',
      )
    }
    throw new UsageError(
      'This config keeps its texts outside a localization catalog (schemaVersion below 13), so a ' +
        'language cannot be picked from it. Render a catalogued copy: copy the file, run ' +
        '`python3 references/localization.py catalog <copy>` on the copy, and pass the copy.',
    )
  }

  const entry = lz.locales.find((l) => isRecord(l) && (l.code === code || l.id === code))
  if (!entry) {
    const have = lz.locales.map((l) => l?.code ?? l?.id).join(', ')
    throw new UsageError(`This flow has no locale "${code}". It has: ${have || 'none'}.`)
  }

  const from = lz.defaultLocale
  const fellBack = {}
  const content = {}
  for (const [id, item] of Object.entries(lz.content)) {
    const values = isRecord(item?.values) ? item.values : {}
    let value = values[entry.id]
    if (isEmpty(item?.kind, value) && from !== entry.id && !isEmpty(item?.kind, values[from])) {
      value = values[from]
      fellBack[item.kind] = (fellBack[item.kind] ?? 0) + 1
    }

    content[id] = {...item, values: isEmpty(item?.kind, value) ? {} : {[entry.id]: value}}
  }

  const out = {...flow, localization: {...lz, content, defaultLocale: entry.id, locales: [entry]}}
  // Some read-backs also echo the legacy top-level pair; keep it in step so nothing disagrees.
  if ('locales' in flow) out.locales = [entry]
  if ('defaultLocale' in flow) out.defaultLocale = entry.id
  return {flow: out, fellBack, code: entry.code ?? entry.id, from}
}

/**
 * A copy that draws the dark appearance. The render page always draws each theme colour's `light`
 * version, whatever the browser's colour scheme, and a colour with no `dark` shows its `light` on a
 * device too; so the copy puts every `dark` in place of its `light`, and each image's or video's
 * dark file in place of its light one. Returns how many colours it swapped, and how many files.
 */
export function darkCopy(flow) {
  const colors = Array.isArray(flow?.theme?.colors) ? flow.theme.colors : []
  let swapped = 0
  const out = colors.map((c) => {
    if (!isRecord(c) || c.dark === undefined || c.dark === null) return c
    swapped += 1
    return {...c, light: c.dark}
  })
  const themed = swapped ? {...flow, theme: {...flow.theme, colors: out}} : flow
  // An image or video with a second file for dark mode (`imageDark`, `videoDark`) shows that file.
  let media = 0
  const withDarkMedia = (node) => {
    if (Array.isArray(node)) return node.map(withDarkMedia)
    if (!isRecord(node)) return node
    const next = Object.fromEntries(Object.entries(node).map(([k, v]) => [k, withDarkMedia(v)]))
    for (const [light, dark] of [['image', 'imageDark'], ['video', 'videoDark']]) {
      if (next[dark] === undefined || next[dark] === null) continue
      next[light] = next[dark]
      media += 1
    }
    return next
  }
  const screens = Array.isArray(themed?.screens) ? withDarkMedia(themed.screens) : themed?.screens
  return {flow: media ? {...themed, screens} : themed, swapped, media}
}

/**
 * The config as each screen stands once its On Appear `showElement` and `hideElement` actions have
 * run, in their order: the page draws the first frame, so text an On Appear reveal shows would
 * otherwise render empty. Only a plain `hidden`/`visible` changes; a conditional visibility is the
 * condition's to decide. Returns the copy and how many elements changed.
 */
export function settledCopy(flow) {
  let changed = 0
  const screens = (flow?.screens ?? []).map((screen) => {
    const map = screen?.elements?.map
    if (!isRecord(map)) return screen
    const next = {...map}
    for (const el of Object.values(map)) {
      for (const it of el?.interactions ?? []) {
        if (it?.trigger !== 'screen-appear') continue
        for (const action of it.actions ?? []) {
          const to = action?.type === 'showElement' ? 'visible' : action?.type === 'hideElement' ? 'hidden' : null
          if (!to) continue
          for (const id of action.payload?.elements ?? []) {
            const target = next[id]
            const now = target?.props?.visibility?.type
            if (!isRecord(target) || !['visible', 'hidden'].includes(now ?? 'visible') || (now ?? 'visible') === to) continue
            next[id] = {...target, props: {...target.props, visibility: {type: to}}}
            changed += 1
          }
        }
      }
    }
    return {...screen, elements: {...screen.elements, map: next}}
  })
  return {flow: changed ? {...flow, screens} : flow, changed}
}

/**
 * The config with `samples` laid over its own `previewValues`, for the render only: a sample a phone
 * would never show must not reach the file the user saves. A sample is a string, a number or a
 * boolean, keyed by variable id, as in the config's own map.
 */
export function withSamples(flow, samples) {
  // The config's own shape, `{"previewValues": {...}}`, is the map it wraps.
  if (isRecord(samples) && Object.keys(samples).length === 1 && isRecord(samples.previewValues)) samples = samples.previewValues
  if (!isRecord(samples)) throw new UsageError('The samples file must hold one JSON object: {"<variable id>": <value>, ...}.')
  // The device locale: the page always reads region "US" and language "en" and takes no value for
  // them, so these two samples become constants in place of the operand. `null` is a device with none.
  const locale = {}
  for (const [id, [shape, says]] of Object.entries(LOCALE_SAMPLES)) {
    if (!(id in samples)) continue
    const v = samples[id]
    if (v !== null && !(typeof v === 'string' && shape.test(v) && !LEGACY_LANGUAGE[v])) {
      const legacy = id === 'system.language' && LEGACY_LANGUAGE[v] ? ` (a device reports ${JSON.stringify(LEGACY_LANGUAGE[v])})` : ''
      throw new UsageError(`${id} takes ${says}, or null for a device with none; not ${JSON.stringify(v)}${legacy}.`)
    }
    locale[id] = v
  }
  samples = Object.fromEntries(Object.entries(samples).filter(([k]) => !(k in LOCALE_SAMPLES)))
  const bad = Object.entries(samples).filter(([, v]) => !['string', 'number', 'boolean'].includes(typeof v)).map(([k]) => k)
  if (bad.length) throw new UsageError(`A sample is a string, a number or a boolean; not for: ${bad.join(', ')}.`)
  // A device has one payment mode per offer; two `true` flags would preview a state no user sees.
  const modes = {}
  for (const [k, v] of Object.entries(samples)) {
    const m = /^(.*)\.(is_free_trial|is_pay_up_front|is_pay_as_you_go)$/.exec(k)
    if (m && v === true) (modes[m[1]] ??= []).push(m[2])
  }
  const two = Object.entries(modes).filter(([, f]) => f.length > 1)
  if (two.length) {
    throw new UsageError(`One payment mode per product: ${two.map(([p, f]) => `${p} has ${f.join(' and ')}`).join('; ')}. ` +
      'Set one of them true and the other two false.')
  }
  const own = isRecord(flow?.previewValues) ? flow.previewValues : {}
  const variables = Array.isArray(flow?.variables) ? flow.variables : []
  // A declared variable with the same id is the app's own, not the device's: leave it.
  const declared = new Set(variables.map((v) => v?.id))
  const swap = Object.fromEntries(Object.entries(locale).filter(([id]) => !declared.has(id)))
  let swapped = Object.keys(swap).length ? withLocaleConstants(flow, swap) : flow
  // A formula that reads an answer, a product or an offer draws as its `{{name}}` token on the
  // page, and the page takes no previewValues key for it. A sample keyed by the formula's own id
  // turns it into a plain variable holding that value, in this copy only.
  const formulas = new Set(variables.filter((v) => v?.valueType === 'formula').map((v) => v.id))
  const results = Object.fromEntries(Object.entries(samples).filter(([k]) => formulas.has(k)))
  const flags = Object.entries(results).filter(([, v]) => typeof v === 'boolean').map(([k]) => k)
  if (flags.length) throw new UsageError(`A formula's sample is a number or a string (a date as the text shows it); not for: ${flags.join(', ')}.`)
  if (Object.keys(results).length) {
    swapped = {...swapped, variables: variables.map((v) => Object.hasOwn(results, v?.id)
      ? {id: v.id, name: v.name, valueType: typeof results[v.id] === 'number' ? 'number' : 'string', value: results[v.id]}
      : v)}
    samples = Object.fromEntries(Object.entries(samples).filter(([k]) => !formulas.has(k)))
  }
  return {...swapped, previewValues: {...own, ...samples}}
}

const LOCALE_SAMPLES = {
  'system.region': [/^[A-Z]{2}$/, 'two upper-case letters, like "DE"'],
  'system.language': [/^[a-z]{2,3}$/, 'two or three lower-case letters, like "de"'],
}
const LEGACY_LANGUAGE = {iw: 'he', in: 'id', ji: 'yi'}

/** Every `{"type": "var", "variableId": <id in swap>}` operand replaced by its constant. */
function withLocaleConstants(node, swap) {
  if (Array.isArray(node)) return node.map((n) => withLocaleConstants(n, swap))
  if (!isRecord(node)) return node
  if (node.type === 'var' && Object.hasOwn(swap, node.variableId)) return {type: 'const', value: swap[node.variableId]}
  return Object.fromEntries(Object.entries(node).map(([k, v]) => [k, withLocaleConstants(v, swap)]))
}

/** Every bound image carries a base64 `previewValue`; the render downloads the full file anyway. */
export function withoutPreviews(node) {
  if (Array.isArray(node)) return node.map(withoutPreviews)
  if (!isRecord(node)) return node
  return Object.fromEntries(Object.entries(node).filter(([k]) => k !== 'previewValue').map(([k, v]) => [k, withoutPreviews(v)]))
}

// ---------------------------------------------------------------------------------------------
// In-page helpers. Each runs inside the render page through page.evaluate, so each is
// self-contained: no closures over this module.

/**
 * Waits for the screen's images, background images and fonts, so a shot never catches a
 * half-loaded image. A fill the page draws as a CSS background image has no `img` to wait on, so
 * each such url is loaded once more, which settles when the browser has it. Returns how many were
 * still loading when `ms` ran out: 0 when everything arrived.
 */
export async function pageWaitForAssets([selector, ms]) {
  const content = document.querySelector(selector)
  const images = [...(content?.querySelectorAll('img') ?? [])].filter((img) => !img.complete)
  const urls = new Set()
  for (const el of content ? [content, ...content.querySelectorAll('*')] : []) {
    for (const m of getComputedStyle(el).backgroundImage.matchAll(/url\(["']?(.*?)["']?\)/g)) urls.add(m[1])
  }
  let pending = images.length + urls.size
  const settle = (done) => () => { pending -= 1; done() }
  const loaded = Promise.all([
    ...images.map((img) => new Promise((done) => {
      const once = settle(done)
      img.addEventListener('load', once, {once: true})
      img.addEventListener('error', once, {once: true})
    })),
    ...[...urls].map((src) => new Promise((done) => {
      const probe = new Image()
      probe.onload = probe.onerror = settle(done)
      probe.src = src
    })),
  ])
  let fontsLoading = 1
  const fonts = Promise.resolve(document.fonts?.ready).then(() => { fontsLoading = 0 })
  await Promise.race([Promise.all([loaded, fonts]), new Promise((done) => setTimeout(done, ms))])
  return pending + fontsLoading
}

/** True when the screen drew no text, image, video, canvas, vector or background image at all. */
export function pageIsBlank(selector) {
  const content = document.querySelector(selector)
  if (!content) return true
  if ((content.innerText ?? '').trim()) return false
  for (const el of content.querySelectorAll('*')) {
    const box = el.getBoundingClientRect()
    if (box.width < 1 || box.height < 1) continue
    if (/^(IMG|SVG|VIDEO|CANVAS|PICTURE)$/i.test(el.tagName)) return false
    if (getComputedStyle(el).backgroundImage !== 'none') return false
  }

  return true
}

/**
 * Hides everything the page draws over the screen that is not part of it: a toast, a maintenance
 * banner, any notice. Only the branches BESIDE the screen's own subtree are touched, and only one
 * painted ABOVE the screen, so nothing the flow draws can be hidden: the page draws a screen's
 * conditional background in a layer beside the content and under it. Returns a short label for
 * each thing hidden.
 */
export function pageHideOverlays(selector) {
  const content = document.querySelector(selector)
  if (!content) return []
  const r = content.getBoundingClientRect()
  const overlaps = (b) => b.width > 0 && b.height > 0 && b.left < r.right && b.right > r.left && b.top < r.bottom && b.bottom > r.top
  const drawn = (el) => {
    const s = getComputedStyle(el)
    return s.display !== 'none' && s.visibility !== 'hidden' && Number(s.opacity) > 0 && overlaps(el.getBoundingClientRect())
  }
  // Above the screen: the browser's own paint order at the middle of the overlap. A layer that
  // takes no hit test (`pointer-events: none`) is not in that list; then a later sibling paints
  // over an earlier one.
  const above = (node, sibling, el) => {
    const b = el.getBoundingClientRect()
    const x = (Math.max(b.left, r.left) + Math.min(b.right, r.right)) / 2
    const y = (Math.max(b.top, r.top) + Math.min(b.bottom, r.bottom)) / 2
    const stack = document.elementsFromPoint(x, y)
    const mine = stack.findIndex((e) => sibling.contains(e))
    if (mine === -1) return Boolean(node.compareDocumentPosition(sibling) & Node.DOCUMENT_POSITION_FOLLOWING)
    const screen = stack.findIndex((e) => content.contains(e))
    return screen === -1 || mine < screen
  }

  const hidden = []
  for (let node = content; node.parentElement; node = node.parentElement) {
    for (const sibling of node.parentElement.children) {
      if (sibling === node || /^(SCRIPT|STYLE|LINK|META|TEMPLATE)$/.test(sibling.tagName)) continue
      const first = [sibling, ...sibling.querySelectorAll('*')].find(drawn)
      if (!first || !above(node, sibling, first)) continue
      sibling.style.setProperty('opacity', '0', 'important')
      hidden.push((sibling.innerText ?? '').trim().replace(/\s+/g, ' ').slice(0, 80) || `a ${sibling.tagName.toLowerCase()} with no text`)
    }
  }

  return hidden
}

/**
 * The screen's own scroll container, when its content is taller than the phone. At least half the
 * screen tall: a review card or a text box with its own overflow is not the screen scrolling.
 */
export function pageScroller(selector) {
  const content = document.querySelector(selector)
  const floor = (content?.clientHeight ?? 0) / 2
  let best = null
  for (const el of content?.querySelectorAll('*') ?? []) {
    if (!/(auto|scroll)/.test(getComputedStyle(el).overflowY) || el.clientHeight < floor) continue
    const extra = el.scrollHeight - el.clientHeight
    if (extra > 1 && (!best || extra > best.extra)) best = {el, extra}
  }

  if (!best) return null
  best.el.setAttribute('data-shot-scroller', '')
  return {client: best.el.clientHeight, scroll: best.el.scrollHeight}
}

// ---------------------------------------------------------------------------------------------
// The browser.

/** Playwright is a run-time dependency of the caller: this cache dir, npx, or the project. */
function loadChromium() {
  const roots = [
    process.cwd(),
    join(homedir(), '.cache', 'adapty-flow-playwright'),
    ...(process.env.PATH ?? '')
      .split(delimiter)
      .filter((dir) => dir.endsWith(join('node_modules', '.bin')))
      .map((dir) => join(dir, '..')),
  ]
  for (const root of roots) {
    for (const name of ['playwright', 'playwright-core']) {
      try {
        return createRequire(join(root, 'noop.js'))(name).chromium
      } catch {
        continue
      }
    }
  }

  return null
}

/** Installed Chromium-based browsers, most likely to work first. */
export function browserCandidates(env = process.env, platform = process.platform) {
  if (platform === 'darwin') {
    const apps = [
      'Google Chrome.app/Contents/MacOS/Google Chrome',
      'Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      'Brave Browser.app/Contents/MacOS/Brave Browser',
      'Chromium.app/Contents/MacOS/Chromium',
      'Google Chrome Beta.app/Contents/MacOS/Google Chrome Beta',
      'Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary',
      'Vivaldi.app/Contents/MacOS/Vivaldi',
      'Opera.app/Contents/MacOS/Opera',
    ]
    return ['/Applications', join(homedir(), 'Applications')].flatMap((dir) => apps.map((app) => join(dir, app)))
  }

  if (platform === 'win32') {
    const roots = [env.PROGRAMFILES, env['PROGRAMFILES(X86)'], env.LOCALAPPDATA].filter(Boolean)
    const exes = [
      'Google/Chrome/Application/chrome.exe',
      'Microsoft/Edge/Application/msedge.exe',
      'BraveSoftware/Brave-Browser/Application/brave.exe',
      'Chromium/Application/chrome.exe',
      'Vivaldi/Application/vivaldi.exe',
    ]
    return roots.flatMap((dir) => exes.map((exe) => join(dir, exe)))
  }

  const names = [
    'google-chrome', 'google-chrome-stable', 'microsoft-edge', 'microsoft-edge-stable', 'brave-browser',
    'brave', 'chromium', 'chromium-browser', 'vivaldi', 'vivaldi-stable', 'opera',
  ]
  const dirs = (env.PATH ?? '').split(delimiter).filter(Boolean)
  return [...dirs.flatMap((dir) => names.map((name) => join(dir, name))), '/snap/bin/chromium']
}

/** Launches the first browser that starts. Returns {browser, name}, or {tried} with each reason. */
async function launch(chromium) {
  const tried = []
  const attempt = async (executablePath) => {
    try {
      // 30 s, not Playwright's 180: a browser that cannot run headless should cost little.
      return await chromium.launch({executablePath, headless: true, timeout: 30_000})
    } catch (error) {
      tried.push(`${executablePath ?? "Playwright's own Chromium"}: ${String(error?.message ?? error).split('\n')[0]}`)
      return null
    }
  }

  if (process.env.CHROME) {
    const browser = await attempt(process.env.CHROME)
    return browser ? {browser, name: process.env.CHROME} : {tried}
  }

  for (const path of [...new Set(browserCandidates())]) {
    if (!existsSync(path)) continue
    const browser = await attempt(path)
    if (browser) return {browser, name: path}
  }

  const browser = await attempt(undefined)
  return browser ? {browser, name: "Playwright's own Chromium"} : {tried}
}

// ---------------------------------------------------------------------------------------------
// One screen.

const brief = (error) => String(error?.message ?? error).split('\n')[0].replace(/\s*Call log:?\s*$/, '')

class RenderError extends Error {
  constructor(message, {final = false} = {}) {
    super(message)
    this.final = final
  }
}

async function renderScreen(context, {appUrl, args, payloadBuffer, configName, screen, out, timeout, retry}) {
  const query = `${screen ? `screen=${encodeURIComponent(screen)}&` : ''}device=${encodeURIComponent(args.device)}` +
    `&orientation=${encodeURIComponent(args.orientation)}`
  const url = `${appUrl}/flow-preview?${query}`
  const page = await context.newPage()
  page.setDefaultTimeout(timeout)
  try {
    // `load` is the wrong signal: it can hang long past the point where the screen is drawn.
    // A host this session cannot reach fails the same way on every screen and on the retry, so
    // it is final, and it says where to look instead of drawing the blocker's error page.
    const blocked = `this session cannot reach ${new URL(appUrl).host}, which is how a sandbox, a proxy or ` +
      'a network allowlist that blocks it answers. Allow that host for the render, or render where it is reachable'
    let response
    try {
      response = await page.goto(url, {timeout, waitUntil: 'domcontentloaded'})
    } catch (error) {
      const unreachable = UNREACHABLE_ERRORS.test(brief(error))
      throw new RenderError(`could not open ${appUrl} (${brief(error)})${unreachable ? `: ${blocked}` : ''}`,
        {final: unreachable})
    }
    const status = response?.status() ?? 0
    if (status >= 400) {
      throw new RenderError(`${appUrl} answered HTTP ${status} instead of the preview page: ${blocked}`, {final: true})
    }

    try {
      await page.locator(CONFIG_INPUT_SELECTOR).setInputFiles({buffer: payloadBuffer, mimeType: 'application/json', name: configName})
    } catch (error) {
      throw new RenderError(`the page never showed its config input (${brief(error)})`)
    }

    const content = page.locator(SCREEN_CONTENT_SELECTOR).first()
    try {
      // Whichever comes first: the screen, or the page's own verdict (which then fails at once
      // instead of after the whole wait).
      const first = await page.waitForFunction(([selector, patterns]) => (document.querySelector(selector) && 'screen') ||
        (patterns.some((p) => new RegExp(p).test(document.body?.innerText ?? '')) && 'verdict'),
      [SCREEN_CONTENT_SELECTOR, FINAL_PAGE_MESSAGES.map((re) => re.source)], {timeout})
      if ((await first.jsonValue()) === 'verdict') throw new Error('the page gave a verdict')
      await content.waitFor({state: 'visible', timeout})
    } catch (error) {
      // The page reports config problems as plain text where the screen would be; that names the
      // actual fault, so show it instead of a timeout.
      const shown = (await page.evaluate(() => document.body.innerText ?? '').catch(() => '')).trim()
      const final = FINAL_PAGE_MESSAGES.some((re) => re.test(shown))
      throw new RenderError(shown ? `the page says: ${shown.slice(0, 300)}` : `nothing drew within ${timeout / 1000}s (${brief(error)})`, {final})
    }

    await page.waitForTimeout(SETTLE_MS)
    const loading = await page.evaluate(pageWaitForAssets, [SCREEN_CONTENT_SELECTOR, IMAGE_WAIT_MS]).catch(() => 0)
    if (loading) {
      console.error(`${screen || 'the default screen'}: ${loading} image(s) or font(s) were still loading after ` +
        `${IMAGE_WAIT_MS / 1000}s, so this shot may draw them missing. Render it again, with no other render running.`)
    }
    // A screen of plain colour is legitimate, so a second blank is shot and named, not failed.
    const blank = await page.evaluate(pageIsBlank, SCREEN_CONTENT_SELECTOR)
    if (blank && !retry) throw new RenderError('the screen drew no text and no image')

    const hidden = await page.evaluate(pageHideOverlays, SCREEN_CONTENT_SELECTOR)
    mkdirSync(dirname(out), {recursive: true})
    if (args['review-screenshot']) {
      const box = await content.boundingBox()
      const size = `${Math.round(box.width * REVIEW.scale)}x${Math.round(box.height * REVIEW.scale)}`
      if (size !== `${REVIEW.width}x${REVIEW.height}`) {
        throw new RenderError(`the screen rendered at ${size}, not ${REVIEW.width}x${REVIEW.height}: Apple would refuse it`, {final: true})
      }

      await content.screenshot({path: out, quality: 90, type: 'jpeg'})
      return {blank, hidden, scroll: null, scrollOut: null}
    }

    await content.screenshot({path: out, type: 'png'})

    const scroll = await page.evaluate(pageScroller, SCREEN_CONTENT_SELECTOR)
    let scrollOut = out.replace(/\.png$/i, '') + '-scroll.png'
    rmSync(scrollOut, {force: true})   // an older render's views would read as this one's
    if (!scroll) scrollOut = null
    if (scroll) {
      const scroller = page.locator('[data-shot-scroller]').first()
      const shots = []
      const tops = []
      for (let top = 0; top < scroll.scroll - scroll.client; top += scroll.client) tops.push(top)
      tops.push(scroll.scroll - scroll.client)
      for (const top of tops) {
        await scroller.evaluate((el, y) => { el.scrollTop = y }, top)
        await page.waitForTimeout(150)
        shots.push((await content.screenshot({type: 'png'})).toString('base64'))
      }

      await stitch(context, shots, scrollOut)
      Object.assign(scroll, {views: shots.length})
    }

    return {blank, hidden, scroll, scrollOut}
  } finally {
    await page.close().catch(() => {})
  }
}

/** Lays the scroll positions side by side, left to right, with the same gutter as montage.py. */
async function stitch(context, shots, out) {
  const page = await context.newPage()
  try {
    const imgs = shots.map((b64) => `<img src="data:image/png;base64,${b64}" style="display:block">`).join('')
    await page.setContent(`<body style="margin:0;background:#fff"><div id="s" style="display:inline-flex;gap:8px;align-items:flex-start">${imgs}</div></body>`)
    await page.evaluate(() => Promise.all([...document.images].map((img) => img.decode())))
    const box = await page.locator('#s').boundingBox()
    await page.setViewportSize({height: Math.ceil(box.height), width: Math.ceil(box.width)})
    await page.locator('#s').screenshot({path: out, type: 'png'})
  } finally {
    await page.close().catch(() => {})
  }
}

/** --to-png: one image file redrawn as a PNG, at `height` pixels when given. Exit 1 when the
 * browser cannot decode it, 3 when no browser starts. */
async function toPng(chromium, input, out, height) {
  const type = {'.jpeg': 'image/jpeg', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}[extname(input).toLowerCase()]
  if (!type) throw new UsageError(`${input}: --to-png takes a .webp, .jpg or .png file`)
  const data = readFileSync(input).toString('base64')
  const launched = await launch(chromium)
  if (!launched.browser) {
    console.error('Could not start a browser. Tried:\n' + launched.tried.map((t) => `  - ${t}`).join('\n'))
    process.exit(3)
  }
  try {
    const page = await (await launched.browser.newContext({deviceScaleFactor: 1, viewport: {height: 1600, width: 1600}})).newPage()
    const size = height ? `;height:${height}px` : ''
    await page.setContent(`<body style="margin:0;background:#fff"><img id="i" src="data:${type};base64,${data}" style="display:block${size}"></body>`)
    if (!(await page.evaluate(() => document.images[0].decode().then(() => true, () => false)))) {
      console.error(`${input}: the browser could not decode this image`)
      process.exit(1)
    }
    const box = await page.locator('#i').boundingBox()
    await page.setViewportSize({height: Math.max(1, Math.ceil(box.height)), width: Math.max(1, Math.ceil(box.width))})
    await page.locator('#i').screenshot({path: out, type: 'png'})
    console.log(out)
  } finally {
    await launched.browser.close().catch(() => {})
  }
}

// ---------------------------------------------------------------------------------------------

async function main() {
  const fail = (message, code = 2) => {
    console.error(`${message}\n${USAGE}`)
    process.exit(code)
  }

  let args
  try {
    ;({values: args} = parseArgs({
      options: {
        'app-url': {type: 'string'},
        appearance: {default: 'light', type: 'string'},
        config: {type: 'string'},
        device: {default: 'iphone-14', type: 'string'},
        height: {type: 'string'},
        locale: {type: 'string'},
        'no-previews': {type: 'boolean'},
        orientation: {default: 'portrait', type: 'string'},
        out: {type: 'string'},
        'preview-values': {type: 'string'},
        'review-screenshot': {type: 'boolean'},
        'save-config': {type: 'string'},
        screen: {multiple: true, type: 'string'},
        settled: {type: 'boolean'},
        'time-limit': {type: 'string'},
        'to-png': {type: 'string'},
      },
    }))
  } catch (error) {
    fail(error.message)
  }

  if (args['to-png']) {
    const height = args.height === undefined ? 0 : Number(args.height)
    if (!args.out) fail('--to-png needs --out <file.png>.')
    if (!Number.isInteger(height) || height < 0) fail(`--height takes a whole number of pixels, not ${args.height}.`)
    const chromium = loadChromium()
    if (!chromium) {
      console.error('Playwright is not installed: npm i --prefix ~/.cache/adapty-flow-playwright playwright-core')
      process.exit(3)
    }
    try {
      await toPng(chromium, resolve(args['to-png']), resolve(args.out), height)
    } catch (error) {
      if (error instanceof UsageError) fail(error.message)
      throw error
    }
    return
  }

  if (!args.config) fail('No config: pass --config <path to the flow JSON>.')
  const review = Boolean(args['review-screenshot'])
  if (review) Object.assign(args, {device: REVIEW.device, orientation: REVIEW.orientation})

  let doc
  let payload
  try {
    doc = JSON.parse(readFileSync(resolve(args.config), 'utf8'))
    payload = normalize(doc)
  } catch (error) {
    fail(`Could not read ${args.config}: ${error.message}`)
  }

  if (!Array.isArray(payload.flow?.screens)) fail(`${args.config} has no screens array; it is not a flow config.`)

  if (args.locale) {
    try {
      const copy = localeCopy(payload.flow, args.locale)
      payload = {...payload, flow: copy.flow}
      const filled = Object.entries(copy.fellBack).map(([kind, n]) => `${n} ${kind}${n === 1 ? '' : 's'}`)
      console.error(`rendering ${copy.code}` + (filled.length
        ? `; it has no value of its own for ${filled.join(', ')}, which show the ${copy.from} value`
        : ''))
    } catch (error) {
      if (error instanceof UsageError) fail(error.message)
      throw error
    }
  }

  if (!['light', 'dark'].includes(args.appearance)) fail(`--appearance takes light or dark, not ${args.appearance}.`)
  if (args.appearance === 'dark') {
    const copy = darkCopy(payload.flow)
    payload = {...payload, flow: copy.flow}
    const files = copy.media ? `, ${copy.media} image or video file${copy.media === 1 ? '' : 's'} for dark mode` : ''
    console.error(copy.swapped || copy.media
      ? `rendering the dark appearance: ${copy.swapped} theme colour${copy.swapped === 1 ? '' : 's'} with a dark version${files}`
      : 'no theme colour and no image or video has a dark version, so the dark appearance looks like the light one')
  }

  if (args['preview-values']) {
    try {
      const samples = JSON.parse(readFileSync(resolve(args['preview-values']), 'utf8'))
      payload = {...payload, flow: withSamples(payload.flow, samples)}
      console.error('rendering with the sample values over the config\'s own; the config file is unchanged')
    } catch (error) {
      if (error instanceof UsageError) fail(error.message)
      fail(`Could not read ${args['preview-values']}: ${error.message}`)
    }
  }

  if (args.settled) {
    const copy = settledCopy(payload.flow)
    payload = {...payload, flow: copy.flow}
    console.error(copy.changed
      ? `rendering each screen after its On Appear: ${copy.changed} element${copy.changed === 1 ? '' : 's'} shown or hidden as it would be`
      : 'no On Appear shows or hides an element, so the screens look as they first appear')
  }

  if (args['no-previews']) payload = withoutPreviews(payload)

  if (args['save-config']) {
    // In the shape it came in, so `flows config preview` and `validate` take the copy too.
    const shaped = doc && typeof doc === 'object' && 'flow' in doc ? payload
      : doc && typeof doc === 'object' && 'config' in doc ? {...doc, config: payload.flow}
        : payload.flow
    writeFileSync(resolve(args['save-config']), JSON.stringify(shaped))
    console.log(resolve(args['save-config']))
    return
  }

  const screens = args.screen?.length ? args.screen : [null]
  const firstScreen = payload.flow.screens[0]?.id
  if (!firstScreen && screens[0] === null) fail(`No screen to render: ${args.config} has no screens.`)
  const outFor = (screen) => {
    const id = screen ?? firstScreen
    const [stem, ext] = review ? ['review', 'jpg'] : ['preview', 'png']
    const template = args.out ?? (screens.length > 1 ? `${stem}-{screen}.${ext}` : `${stem}.${ext}`)
    if (screens.length > 1 && !template.includes('{screen}')) {
      fail(`Several screens need {screen} in --out, e.g. --out /abs/dir/shot-{screen}.png (got ${template}).`)
    }

    return resolve(template.replaceAll('{screen}', id))
  }

  const outs = screens.map(outFor)
  const limitS = Number(args['time-limit'] ?? 0)
  const appUrl = (args['app-url'] ?? process.env.ADAPTY_APP_URL ?? DEFAULT_APP_URL).replace(/\/+$/, '')

  const chromium = loadChromium()
  if (!chromium) {
    console.error(
      'Playwright is not installed. Install it once (no browser download; it uses your installed browser):\n' +
        '  npm i --prefix ~/.cache/adapty-flow-playwright playwright-core\n' +
        'then run this from that directory.',
    )
    process.exit(3)
  }

  const launched = await launch(chromium)
  if (!launched.browser) {
    console.error(
      'Could not start a browser. Tried:\n' + launched.tried.map((t) => `  - ${t}`).join('\n') + '\n' +
        'Set CHROME=/path/to/a Chromium-based browser (Chrome, Chromium, Edge, Brave), or install\n' +
        "Playwright's own Chromium once: npx playwright install chromium",
    )
    process.exit(3)
  }

  console.error(`browser: ${launched.name}`)
  const started = Date.now()
  const missed = []
  let rendered = 0
  let verdicts = 0
  try {
    // Room for the largest frame (ipad-pro-13, landscape) with the page's margin, so the whole
    // screen is on the viewport and nothing the page pins to the window edge lands on it.
    const context = await launched.browser.newContext({
      deviceScaleFactor: review ? REVIEW.scale : 1,
      viewport: {height: 1600, width: 1600},
    })
    const payloadBuffer = Buffer.from(JSON.stringify(payload))
    for (const [i, screen] of screens.entries()) {
      const label = screen ?? firstScreen
      if (limitS > 0 && (Date.now() - started) / 1000 > limitS) {
        missed.push(...screens.slice(i).map((s) => s ?? firstScreen))
        console.error(`time limit of ${limitS}s reached; not rendered: ${missed.join(' ')}`)
        break
      }

      console.error(`[${i + 1}/${screens.length}] ${label}`)
      const t0 = Date.now()
      const job = {appUrl, args, configName: basename(args.config), out: outs[i], payloadBuffer, screen}
      let result
      try {
        result = await renderScreen(context, {...job, timeout: TIMEOUT_MS})
      } catch (error) {
        if (!(error instanceof RenderError)) throw error
        if (error.final) {
          console.error(`   NOT RENDERED ${label}: ${error.message}`)
          missed.push(label)
          verdicts += 1
          continue
        }

        console.error(`   retrying ${label} once, with a longer wait: ${error.message}`)
        try {
          result = await renderScreen(context, {...job, retry: true, timeout: RETRY_TIMEOUT_MS})
          console.error(`   ${label} rendered on the retry`)
        } catch (again) {
          if (!(again instanceof RenderError)) throw again
          console.error(`   NOT RENDERED ${label}: ${again.message}`)
          missed.push(label)
          continue
        }
      }

      rendered += 1
      const secs = ((Date.now() - t0) / 1000).toFixed(1)
      console.error(`   ${label} in ${secs}s`)
      if (result.blank) console.error(`   ${label} drew no text and no image, twice: LOOK AT IT before trusting it`)
      for (const what of result.hidden) console.error(`   hid something the page drew over the screen: "${what}"`)
      if (result.scroll) {
        console.error(`   ${label} scrolls: ${result.scroll.scroll}pt of content in a ${result.scroll.client}pt screen, ` +
          `${result.scroll.views} views left to right in ${basename(result.scrollOut)}`)
      }

      console.log(outs[i])
      if (result.scrollOut) console.log(result.scrollOut)
    }
  } finally {
    await launched.browser.close().catch(() => {})
  }

  if (missed.length) {
    console.error(`${rendered} of ${screens.length} rendered; not rendered: ${missed.join(' ')}`)
    // 4: the page never drew anything and never said why, so another way into it may work.
    process.exitCode = rendered === 0 && verdicts === 0 ? 4 : 1
  }
}

/** argv[1] as the real path: Node resolves import.meta.url through symlinks, a symlinked install
 * would otherwise never match and exit 0 having done nothing. */
function invokedPath() {
  if (!process.argv[1]) return null
  try {
    return realpathSync(process.argv[1])
  } catch {
    return resolve(process.argv[1])
  }
}

if (invokedPath() === fileURLToPath(import.meta.url)) {
  await main()
}
