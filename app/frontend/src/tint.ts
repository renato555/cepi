// The colour of the day: what is in front takes its colour from its dish. A photo's backdrop gives the hue; lightness
// is kept in ranges in which the text on it always has enough contrast. See docs/plans/redesign.md.

import { useEffect, useLayoutEffect, useState, type CSSProperties } from 'react'
import { mondayOf } from './days'

export type Tint = {
  /** The surface, and what is written on it. */
  color: string
  ink: string
  /** Always dark and always light, for buttons. */
  deep: string
  pale: string
}

type Lab = { l: number; a: number; b: number }

/** sRGB (0 to 255) as OKLab. */
export function toLab(red: number, green: number, blue: number): Lab {
  const [r, g, b] = [red, green, blue].map((value) => {
    const part = value / 255
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4
  })
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return {
    l: 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    a: 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    b: 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  }
}

const between = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value))
const oklch = (l: number, c: number, h: number) => `oklch(${l.toFixed(3)} ${c.toFixed(3)} ${h.toFixed(1)})`

/** A tint near this colour. */
export function tintNear({ l, a, b }: Lab): Tint {
  const chroma = Math.hypot(a, b)
  const hue = ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360
  const strength = between(chroma, 0.03, 0.13)
  const deep = oklch(0.27, Math.min(0.07, strength), hue)
  const pale = oklch(0.9, Math.min(0.08, strength), hue)
  if (l < 0.5) return { color: oklch(between(l, 0.3, 0.38), Math.min(0.07, strength), hue), ink: pale, deep, pale }
  return { color: oklch(between(l, 0.77, 0.88), strength, hue), ink: deep, deep, pale }
}

const fixed = (red: number, green: number, blue: number) => tintNear(toLab(red, green, blue))

/** For the days of the week and for recipes without a photo. */
const FIXED: Tint[] = [
  fixed(198, 207, 180),
  fixed(239, 203, 115),
  fixed(214, 200, 223),
  fixed(226, 134, 112),
  fixed(84, 54, 74),
  fixed(176, 209, 196),
  fixed(224, 180, 110),
]

/** The day's own colour, for when no photo gives one. */
export const dayTint = (day: string) =>
  FIXED[Math.round((Date.parse(day) - Date.parse(mondayOf(day))) / 86_400_000)] ?? FIXED[0]

/** The colour of the nth day of a week. */
export const weekdayTint = (index: number) => FIXED[index % 7]

/** Always the same one for the same recipe. */
export const recipeTint = (key: string) => FIXED[[...key].reduce((sum, letter) => sum + letter.charCodeAt(0), 0) % 7]

/** The tint of what is around the dish: the photo's edge, where the light falls on it. */
export function tintOfPixels(pixels: Uint8ClampedArray, size: number): Tint {
  const edge: Lab[] = []
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++)
      if (Math.min(x, y, size - 1 - x, size - 1 - y) < 2) {
        const at = (y * size + x) * 4
        edge.push(toLab(pixels[at], pixels[at + 1], pixels[at + 2]))
      }
  // The more colourful half is the backdrop rather than cloth or cutlery, and its lightest part isn't in shadow.
  const colourful = edge.sort((p, q) => Math.hypot(q.a, q.b) - Math.hypot(p.a, p.b)).slice(0, edge.length / 2)
  const lit = colourful.sort((p, q) => q.l - p.l).slice(0, colourful.length / 6)
  const mean = (key: keyof Lab) => lit.reduce((sum, each) => sum + each[key], 0) / lit.length
  return tintNear({ l: mean('l'), a: mean('a'), b: mean('b') })
}

const SIZE = 24
const known = new Map<string, Promise<Tint | null>>()

/** Null when the photo can't be read. Photos are on this site, so the page may look at them. */
function readTint(url: string): Promise<Tint | null> {
  let reading = known.get(url)
  if (!reading) {
    reading = new Promise((resolve) => {
      const image = new Image()
      image.onerror = () => resolve(null)
      image.onload = () => {
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = SIZE
        const context = canvas.getContext('2d', { willReadFrequently: true })
        if (!context) return resolve(null)
        context.drawImage(image, 0, 0, SIZE, SIZE)
        resolve(tintOfPixels(context.getImageData(0, 0, SIZE, SIZE).data, SIZE))
      }
      image.src = url
    })
    known.set(url, reading)
  }
  return reading
}

/** The photo's tint, and `otherwise` until it is known or when there is no photo. */
export function useTint(url: string | null | undefined, otherwise: Tint): Tint {
  const [read, setRead] = useState<{ url: string; tint: Tint | null } | null>(null)
  useEffect(() => {
    if (!url) return
    let active = true
    void readTint(url).then((tint) => active && setRead({ url, tint }))
    return () => {
      active = false
    }
  }, [url])
  return (read?.url === url && read?.tint) || otherwise
}

export const tintStyle = ({ color, ink, deep, pale }: Tint) =>
  ({ '--tint': color, '--tint-ink': ink, '--deep': deep, '--pale': pale }) as CSSProperties

// --- the whole app --------------------------------------------------------------------------------

const KEY = 'cepi.tint'
/** Today's, which pages without a dish of their own have. */
let todays: Tint | null = null

function show(tint: Tint | null) {
  for (const [name, value] of Object.entries(tintStyle(tint ?? FIXED[1])))
    document.documentElement.style.setProperty(name, String(value))
}

/** Before anything shows: the colour of the last visit. */
export function startTint() {
  try {
    todays = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Tint | null
  } catch {
    // The usual colour, then.
  }
  show(todays)
}

/** Gives the app this tint while the page is open. `keep`: it is today's, so other pages have it too. */
export function useAppTint(tint: Tint | null, keep = false) {
  const text = tint && JSON.stringify(tint)
  useLayoutEffect(() => {
    if (!text) return
    const chosen = JSON.parse(text) as Tint
    show(chosen)
    if (keep) {
      todays = chosen
      try {
        localStorage.setItem(KEY, text)
      } catch {
        // It lasts as long as the page.
      }
    }
    return () => show(todays)
  }, [text, keep])
}
