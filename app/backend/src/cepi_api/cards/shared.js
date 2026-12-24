// What the pages in this folder share. The page has a <main>, a function show(result), and calls hello at its end.

// --- the AI app around this page: JSON-RPC over postMessage ---
let calls = 0
const waiting = new Map()
const send = (message) => window.parent.postMessage({ jsonrpc: '2.0', ...message }, '*')
const ask = (method, params) =>
  new Promise((resolve, reject) => {
    waiting.set(++calls, { resolve, reject })
    send({ id: calls, method, params })
  })
window.addEventListener('message', ({ source, data }) => {
  if (source !== window.parent || data?.jsonrpc !== '2.0') return
  if (data.method === undefined) {
    const call = waiting.get(data.id)
    waiting.delete(data.id)
    if (data.error) call?.reject(data.error)
    else call?.resolve(data.result)
  } else if (data.id !== undefined) send({ id: data.id, result: {} }) // a ping, or that it is over
  else if (data.method === 'ui/notifications/tool-result') show(data.params)
  else if (data.method === 'ui/notifications/host-context-changed') dress(data.params)
})

// The colour of the day, from Monday: `weekdayTint` in the frontend's `tint.ts`, as [--tint, --tint-ink, --deep, --pale].
const DAYS = [
  ['.840 .038 122.2', '.270 .038 122.2', '.270 .038 122.2', '.900 .038 122.2'],
  ['.855 .115 87.7', '.270 .070 87.7', '.270 .070 87.7', '.900 .080 87.7'],
  ['.851 .035 312.4', '.270 .035 312.4', '.270 .035 312.4', '.900 .035 312.4'],
  ['.770 .118 34.3', '.270 .070 34.3', '.270 .070 34.3', '.900 .080 34.3'],
  ['.376 .053 339.9', '.900 .053 339.9', '.270 .053 339.9', '.900 .053 339.9'],
  ['.833 .040 169.5', '.270 .040 169.5', '.270 .040 169.5', '.900 .040 169.5'],
  ['.794 .102 78.1', '.270 .070 78.1', '.270 .070 78.1', '.900 .080 78.1'],
]
const today = DAYS[(new Date().getDay() + 6) % 7]
for (const [at, name] of ['--tint', '--tint-ink', '--deep', '--pale'].entries()) document.documentElement.style.setProperty(name, `oklch(${today[at]})`)

/** What we take from the AI app: light or dark, and its font for where ours isn't allowed. */
function dress(context) {
  const page = document.documentElement
  if (context?.theme) page.style.colorScheme = context.theme
  const { variables, css } = context?.styles ?? {}
  if (variables?.['--font-sans']) page.style.setProperty('--font-sans', variables['--font-sans'])
  if (css?.fonts) {
    const style = document.getElementById('fonts') ?? document.head.appendChild(document.createElement('style'))
    style.id = 'fonts'
    style.textContent = css.fonts
  }
}

function element(name, className, ...inside) {
  const made = document.createElement(name)
  if (className) made.className = className
  made.append(...inside)
  return made
}
function icon(paths) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  for (const [name, value] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6, 'stroke-linecap': 'round', 'aria-hidden': true })) svg.setAttribute(name, value)
  svg.innerHTML = paths
  return svg
}

/** Tells the app that the page is ready for the answer, and how high it is. */
function hello(name) {
  ask('ui/initialize', {
    protocolVersion: '2026-01-26',
    appInfo: { name, version: '1.0.0' },
    appCapabilities: { availableDisplayModes: ['inline'] },
  }).then((host) => {
    dress(host?.hostContext)
    send({ method: 'ui/notifications/initialized', params: {} })
    const page = document.querySelector('main')
    let last = 0
    const size = () => {
      const height = Math.ceil(page.getBoundingClientRect().height)
      if (!height || height === last) return
      last = height
      send({ method: 'ui/notifications/size-changed', params: { height } })
    }
    new ResizeObserver(size).observe(page)
    size()
  })
}
