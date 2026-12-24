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

/** The app's own colours and type. */
function dress(context) {
  const page = document.documentElement
  if (context?.theme) page.style.colorScheme = context.theme
  for (const [name, value] of Object.entries(context?.styles?.variables ?? {})) {
    if (name.startsWith('--') && value) page.style.setProperty(name, value)
  }
  const fonts = context?.styles?.css?.fonts
  if (fonts) {
    const style = document.getElementById('fonts') ?? document.head.appendChild(document.createElement('style'))
    style.id = 'fonts'
    style.textContent = fonts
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
