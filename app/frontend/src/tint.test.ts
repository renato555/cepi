import { expect, test } from 'vitest'
import { dayTint, tintNear, tintOfPixels, toLab } from './tint'

/** "oklch(0.780 0.100 25.0)" as numbers. */
const read = (color: string) => color.match(/[\d.]+/g)!.map(Number)

test('colours become OKLab as its definition says', () => {
  // Known values: CSS Color 4 gives red as oklab(0.628 0.225 0.126), yellow as oklab(0.968 -0.071 0.199).
  const red = toLab(255, 0, 0)
  expect([red.l, red.a, red.b].map((n) => n.toFixed(3))).toEqual(['0.628', '0.225', '0.126'])
  const yellow = toLab(255, 255, 0)
  expect([yellow.l, yellow.a, yellow.b].map((n) => n.toFixed(3))).toEqual(['0.968', '-0.071', '0.199'])
})

test('a tint keeps the hue, and lightness far enough apart to read', () => {
  for (let hue = 0; hue < 360; hue += 30)
    for (const l of [0, 0.3, 0.49, 0.5, 0.7, 1]) {
      const rad = (hue * Math.PI) / 180
      const tint = tintNear({ l, a: 0.1 * Math.cos(rad), b: 0.1 * Math.sin(rad) })
      const [color, ink] = [read(tint.color), read(tint.ink)]
      expect(Math.abs(color[0] - ink[0])).toBeGreaterThanOrEqual(0.469)
      expect(Math.round(color[2]) % 360).toBe(hue)
    }
})

test('a photo gives the colour of its edge, not of the dish in the middle', () => {
  const size = 24
  const pixels = new Uint8ClampedArray(size * size * 4)
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      const edge = Math.min(x, y, size - 1 - x, size - 1 - y) < 2
      pixels.set(edge ? [239, 203, 115, 255] : [30, 60, 200, 255], (y * size + x) * 4)
    }
  const hue = read(tintOfPixels(pixels, size).color)[2]
  expect(hue).toBeGreaterThan(70)
  expect(hue).toBeLessThan(100)
})

test('each day of a week has its own colour, the same every week', () => {
  const week = ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-25', '2026-12-26', '2026-12-27']
  expect(new Set(week.map((day) => dayTint(day).color)).size).toBe(7)
  expect(dayTint('2026-12-28')).toEqual(dayTint('2026-12-21'))
})
