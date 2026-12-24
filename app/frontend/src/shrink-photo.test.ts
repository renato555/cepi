import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { shrinkPhoto } from './shrink-photo'

// jsdom can't decode or draw, so these stand in for the browser.
const smaller = new Blob(['smaller'], { type: 'image/jpeg' })
const file = new File(['pixels'], 'photo.jpg', { type: 'image/jpeg' })
const context = { fillRect: vi.fn(), drawImage: vi.fn() }

function photoOf(width: number, height: number) {
  vi.spyOn(HTMLImageElement.prototype, 'naturalWidth', 'get').mockReturnValue(width)
  vi.spyOn(HTMLImageElement.prototype, 'naturalHeight', 'get').mockReturnValue(height)
}

const { createObjectURL, revokeObjectURL } = URL

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:photo')
  URL.revokeObjectURL = vi.fn()
  HTMLImageElement.prototype.decode = vi.fn(async () => {})
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(context as unknown as null)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(smaller))
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.clearAllMocks()
  Object.assign(URL, { createObjectURL, revokeObjectURL })
  Reflect.deleteProperty(HTMLImageElement.prototype, 'decode')
})

test('a large photo is drawn smaller, in its own proportions', async () => {
  photoOf(3000, 4000)
  expect(await shrinkPhoto(file)).toBe(smaller)
  const [canvas] = vi.mocked(HTMLCanvasElement.prototype.getContext).mock.contexts as HTMLCanvasElement[]
  expect([canvas.width, canvas.height]).toEqual([1800, 2400])
  expect(context.drawImage).toHaveBeenCalledWith(expect.any(HTMLImageElement), 0, 0, 1800, 2400)
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:photo')
})

test('a photo that is small enough is sent as it is', async () => {
  photoOf(2400, 1800)
  expect(await shrinkPhoto(file)).toBe(file)
  expect(context.drawImage).not.toHaveBeenCalled()
})

test('what the browser cannot decode or write is sent as it is, for the backend to judge', async () => {
  photoOf(4000, 3000)
  vi.mocked(HTMLCanvasElement.prototype.toBlob).mockImplementation((done) => done(null))
  expect(await shrinkPhoto(file)).toBe(file)

  HTMLImageElement.prototype.decode = vi.fn(() => Promise.reject(new DOMException('no', 'EncodingError')))
  expect(await shrinkPhoto(file)).toBe(file)
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(2)
})
